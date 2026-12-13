"""Running a CSV import: check every row, decide, then write the register.

Three passes over the uploaded file, in order:
  1. count the data rows, so progress can be reported as a percentage;
  2. validate each row and record the verdict in ImportRow;
  3. only if the file passes the quality gate, upsert the good rows into Item.

Nothing is written to the register until the gate has passed, so a rejected file
can never leave half its lines behind.
"""

from __future__ import annotations

import csv
import io
import logging
from collections.abc import Iterator
from contextlib import contextmanager

from django.conf import settings
from django.utils import timezone

from inventory import audit
from inventory.models import Item, ItemAudit

from .models import TERMINAL_STATUSES, ImportJob, ImportRow, ImportStatus, RowStatus
from .parsing import CsvFormatError, HeaderCheck, ParsedRow, check_header, iter_parsed_rows

logger = logging.getLogger(__name__)

# Keep the offending text for the first N rejected rows only; a wholly broken file
# can otherwise store tens of thousands of duplicate payloads.
RAW_ROWS_KEPT = 2000


@contextmanager
def _open_csv(job: ImportJob) -> Iterator[tuple[HeaderCheck, Iterator[list[str]]]]:
    """Open the job's stored file as CSV, with the header already validated."""
    try:
        binary = job.source_file.open("rb")
    except FileNotFoundError as exc:
        raise CsvFormatError("The uploaded file is no longer available.") from exc

    with binary:
        text = io.TextIOWrapper(binary, encoding="utf-8-sig", newline="")
        reader = csv.reader(text)
        try:
            try:
                header_row = next(reader)
            except StopIteration:
                raise CsvFormatError("The file is empty.") from None
            header = check_header(header_row)
            yield header, reader
        except UnicodeDecodeError as exc:
            raise CsvFormatError("The file is not valid UTF-8 text.") from exc


def count_data_rows(job: ImportJob) -> int:
    with _open_csv(job) as (_, reader):
        return sum(1 for cells in reader if any((cell or "").strip() for cell in cells))


def _parsed_rows(job: ImportJob) -> Iterator[ParsedRow]:
    with _open_csv(job) as (header, reader):
        yield from iter_parsed_rows(header, reader)


def _validate_rows(job: ImportJob) -> None:
    """Pass 2: record one ImportRow per data line and keep progress current."""
    batch: list[ImportRow] = []
    raw_kept = 0
    valid = invalid = processed = 0

    for parsed in _parsed_rows(job):
        processed += 1
        row_raw: dict[str, str] = {}
        if parsed.is_valid:
            valid += 1
            status = RowStatus.VALID
        else:
            invalid += 1
            status = RowStatus.INVALID
            if raw_kept < RAW_ROWS_KEPT:
                row_raw = parsed.raw
                raw_kept += 1

        batch.append(
            ImportRow(
                job=job,
                row_number=parsed.row_number,
                sku=parsed.sku,
                status=status,
                error_message="; ".join(parsed.errors),
                raw=row_raw,
            )
        )

        if len(batch) >= settings.IMPORT_BATCH_SIZE:
            ImportRow.objects.bulk_create(batch)
            batch.clear()
            job.processed_rows = processed
            job.valid_rows = valid
            job.invalid_rows = invalid
            job.save(update_fields=["processed_rows", "valid_rows", "invalid_rows"])

    if batch:
        ImportRow.objects.bulk_create(batch)
    job.processed_rows = processed
    job.valid_rows = valid
    job.invalid_rows = invalid
    job.save(update_fields=["processed_rows", "valid_rows", "invalid_rows"])


def _upsert(batch: list[dict], job: ImportJob) -> tuple[int, int, int]:
    """Insert-or-update by SKU. Returns (created, updated, unchanged).

    Changed rows land in the item audit trail, attributed to whoever uploaded the file.
    Rows that matched by SKU but moved no field are counted as unchanged, not updated.
    """
    skus = [row["sku"] for row in batch]
    before = {item.sku: item for item in Item.objects.filter(sku__in=skus)}
    now = timezone.now()
    items = [Item(**row, created_at=now, updated_at=now) for row in batch]
    Item.objects.bulk_create(
        items,
        batch_size=len(items),
        update_conflicts=True,
        unique_fields=["sku"],
        update_fields=[
            "name",
            "category",
            "manufacturer",
            "quantity",
            "unit_price",
            "ownership",
            "assigned_to",
            "department",
            "custodian",
            "updated_at",
        ],
    )

    entries = audit.entries_for_import(
        rows=batch,
        before=before,
        after={item.sku: item for item in items},
        job=job,
    )
    if entries:
        ItemAudit.objects.bulk_create(entries, batch_size=len(entries))

    unchanged = sum(
        1
        for row in batch
        if (previous := before.get(row["sku"])) is not None
        and not audit.diff(audit.snapshot(previous), audit.snapshot(row))
    )
    updated = len(before) - unchanged
    return len(batch) - len(before), updated, unchanged


def _apply_rows(job: ImportJob) -> None:
    """Pass 3: write the rows that validated cleanly, counting creations, updates and
    rows that were already up to date."""
    batch: list[dict] = []
    created = updated = unchanged = 0

    def flush() -> None:
        nonlocal created, updated, unchanged
        made, changed, same = _upsert(batch, job)
        created += made
        updated += changed
        unchanged += same
        batch.clear()
        job.created_rows = created
        job.updated_rows = updated
        job.unchanged_rows = unchanged
        job.save(update_fields=["created_rows", "updated_rows", "unchanged_rows"])

    for parsed in _parsed_rows(job):
        if not parsed.is_valid or parsed.values is None:
            continue
        batch.append(parsed.values)
        if len(batch) >= settings.IMPORT_BATCH_SIZE:
            flush()

    if batch:
        flush()

    job.created_rows = created
    job.updated_rows = updated
    job.unchanged_rows = unchanged
    job.save(update_fields=["created_rows", "updated_rows", "unchanged_rows"])


def _finish(job: ImportJob, status: str) -> ImportJob:
    job.status = status
    job.finished_at = timezone.now()
    job.save(update_fields=["status", "finished_at"])
    return job


def run_import(job_id: int) -> ImportJob:
    """Execute the import for a job. Safe to call twice: a finished job is left alone."""
    job = ImportJob.objects.get(pk=job_id)
    if job.status in TERMINAL_STATUSES:
        logger.info("import job %s already finished (%s), skipping", job.pk, job.status)
        return job

    job.status = ImportStatus.VALIDATING
    job.started_at = timezone.now()
    job.finished_at = None
    job.error_message = ""
    job.rejection_reason = ""
    job.save(
        update_fields=[
            "status",
            "started_at",
            "finished_at",
            "error_message",
            "rejection_reason",
        ]
    )

    try:
        total = count_data_rows(job)
        max_rows = settings.IMPORT_MAX_ROWS
        if total > max_rows:
            raise CsvFormatError(f"The file has {total:,} data rows; the limit is {max_rows:,}.")
        if total == 0:
            raise CsvFormatError("The file has a header row but no data rows.")

        job.total_rows = total
        job.save(update_fields=["total_rows"])

        _validate_rows(job)

        ratio = job.invalid_rows / job.total_rows if job.total_rows else 0.0
        job.invalid_ratio = round(ratio, 4)
        limit = settings.IMPORT_MAX_INVALID_RATIO

        if ratio > limit:
            job.rejection_reason = (
                f"{job.invalid_rows:,} of {job.total_rows:,} rows ({ratio:.1%}) failed "
                f"validation; the limit is {limit:.0%}. Nothing was imported - fix the "
                "rows listed below and upload the file again."
            )
            job.save(update_fields=["invalid_ratio", "rejection_reason"])
            logger.warning("import job %s rejected: %s", job.pk, job.rejection_reason)
            return _finish(job, ImportStatus.REJECTED)

        job.save(update_fields=["invalid_ratio"])

        job.status = ImportStatus.IMPORTING
        job.save(update_fields=["status"])
        _apply_rows(job)

        final = ImportStatus.COMPLETED_WITH_ERRORS if job.invalid_rows else ImportStatus.COMPLETED
        logger.info(
            "import job %s finished as %s: %s created, %s updated, %s rejected",
            job.pk,
            final,
            job.created_rows,
            job.updated_rows,
            job.invalid_rows,
        )
        return _finish(job, final)

    except CsvFormatError as exc:
        job.rejection_reason = str(exc)
        job.save(update_fields=["rejection_reason"])
        logger.warning("import job %s rejected: %s", job.pk, exc)
        return _finish(job, ImportStatus.REJECTED)

    except Exception as exc:  # noqa: BLE001 - the job must never stay "running"
        job.error_message = f"{type(exc).__name__}: {exc}"
        job.save(update_fields=["error_message"])
        logger.exception("import job %s failed", job.pk)
        _finish(job, ImportStatus.FAILED)
        raise

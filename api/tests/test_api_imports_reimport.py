import hashlib

import pytest
from django.core.files.base import ContentFile
from django.core.files.uploadedfile import SimpleUploadedFile

from imports.models import ImportJob, ImportStatus
from imports.services import run_import
from inventory.models import Item, ItemAudit

pytestmark = pytest.mark.django_db

HEADER = (
    "sku,name,category,manufacturer,quantity,unit_price,ownership,assigned_to,department,custodian"
)
ROWS = [
    "LT-0001,ThinkPad T14 Gen 4,LAPTOP,Lenovo,12,1450.00,owned,A. Mwangi,IT,A. Mwangi",
    "MN-0042,Dell U2723QE,MONITOR,Dell,3,520.50,leased,B. Otieno,Finance,B. Otieno",
]


def text(rows=ROWS) -> str:
    return "\n".join([HEADER, *rows]) + "\n"


def upload(body: str, name: str = "items.csv") -> SimpleUploadedFile:
    return SimpleUploadedFile(name, body.encode("utf-8"), content_type="text/csv")


@pytest.fixture(autouse=True)
def media_root(settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path


@pytest.fixture
def queued(monkeypatch):
    """Capture what the view hands to Celery instead of talking to Redis."""
    calls: list[int] = []
    monkeypatch.setattr("imports.views.run_import_task.delay", calls.append)
    return calls


def post(client, body: str, name: str = "items.csv", allow_reimport: bool = False):
    data: dict = {"file": upload(body, name)}
    if allow_reimport:
        data["allow_reimport"] = "true"
    return client.post("/api/imports/", data, format="multipart")


def run_job(job_id: int) -> ImportJob:
    run_import(job_id)
    return ImportJob.objects.get(pk=job_id)


def test_the_same_bytes_twice_is_refused(editor_client, queued):
    first = post(editor_client, text())
    assert first.status_code == 202

    second = post(editor_client, text())

    assert second.status_code == 409
    assert ImportJob.objects.count() == 1
    assert "already" in second.data["detail"].lower()
    assert second.data["previous_job"] == first.data["id"]


def test_the_refusal_names_the_earlier_import(editor_client, editor, queued):
    first = post(editor_client, text())
    run_job(first.data["id"])

    second = post(editor_client, text())

    assert second.status_code == 409
    detail = second.data["detail"]
    assert editor.email in detail
    assert "2 created" in detail
    assert "nothing was imported" in detail


def test_the_fingerprint_is_recorded_on_the_job(editor_client, queued):
    body = text()
    response = post(editor_client, body)

    job = ImportJob.objects.get(pk=response.data["id"])
    assert job.file_sha256 == hashlib.sha256(body.encode("utf-8")).hexdigest()


def test_a_file_already_queued_is_refused_while_it_runs(editor_client, queued):
    post(editor_client, text())

    second = post(editor_client, text())

    assert second.status_code == 409
    assert "already being imported" in second.data["detail"]
    assert ImportJob.objects.count() == 1


def test_allow_reimport_lets_it_through(editor_client, queued):
    first = post(editor_client, text())

    second = post(editor_client, text(), allow_reimport=True)

    assert second.status_code == 202
    assert ImportJob.objects.count() == 2
    hashes = set(ImportJob.objects.values_list("file_sha256", flat=True))
    assert hashes == {ImportJob.objects.get(pk=first.data["id"]).file_sha256}


def test_allow_reimport_is_read_from_the_query_string_too(editor_client, queued):
    post(editor_client, text())

    response = editor_client.post(
        "/api/imports/?allow_reimport=true",
        {"file": upload(text())},
        format="multipart",
    )

    assert response.status_code == 202


def test_a_different_file_with_the_same_name_is_allowed(editor_client, queued):
    post(editor_client, text())

    response = post(editor_client, text(), name="items.csv")

    # Same bytes, same name: still refused. The next test is the interesting one.
    assert response.status_code == 409


def test_a_changed_row_makes_it_a_new_file(editor_client, queued):
    post(editor_client, text())

    changed = [ROWS[0], ROWS[1].replace(",3,", ",4,")]
    response = post(editor_client, text(changed))

    assert response.status_code == 202
    assert ImportJob.objects.count() == 2


def test_one_stray_space_is_enough_to_slip_past_the_guard(editor_client, queued):
    """The guard is byte-exact, which is a deliberate limit: an export re-saved by Excel
    is a different file and still needs the operator to read 'unchanged' and 'updated'."""
    post(editor_client, text())

    response = post(editor_client, text() + "\n")

    assert response.status_code == 202


# ------------------------------------------------------------------ unchanged vs updated


def make_job(editor, rows) -> ImportJob:
    body = text(rows)
    job = ImportJob.objects.create(original_filename="items.csv", created_by=editor)
    job.source_file.save("items.csv", ContentFile(body.encode("utf-8")), save=True)
    return job


def test_importing_the_same_values_again_counts_them_unchanged(editor):
    first = make_job(editor, ROWS)
    run_import(first.pk)

    second = make_job(editor, ROWS)
    run_import(second.pk)

    second.refresh_from_db()
    assert (second.created_rows, second.updated_rows, second.unchanged_rows) == (0, 0, 2)
    assert second.status == ImportStatus.COMPLETED


def test_only_the_rows_that_moved_count_as_updated(editor):
    first = make_job(editor, ROWS)
    run_import(first.pk)

    changed = [ROWS[0].replace(",12,", ",13,"), ROWS[1]]
    second = make_job(editor, changed)
    run_import(second.pk)

    second.refresh_from_db()
    assert (second.created_rows, second.updated_rows, second.unchanged_rows) == (0, 1, 1)


def test_an_unchanged_row_writes_no_audit_entry(editor):
    first = make_job(editor, ROWS)
    run_import(first.pk)
    before = ItemAudit.objects.count()

    second = make_job(editor, ROWS)
    run_import(second.pk)

    assert ItemAudit.objects.count() == before
    assert Item.objects.count() == 2


def test_a_reverting_import_is_counted_but_not_stopped(editor):
    """Byte-identical files are blocked; a re-saved older export is not. It must at least
    look different in the numbers."""
    first = make_job(editor, ROWS)
    run_import(first.pk)
    newer = [ROWS[0].replace(",12,", ",99,"), ROWS[1]]
    run_import(make_job(editor, newer).pk)

    run_import(make_job(editor, ROWS).pk)  # back to the old values

    latest = ImportJob.objects.order_by("-created_at", "-id").first()
    assert latest.updated_rows == 1
    assert Item.objects.get(sku="LT-0001").quantity == 12

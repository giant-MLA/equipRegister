"""Turning a change into an audit row.

Everything that writes to Item goes through here so the trail is uniform: the API
(viewer-safe manual edits) and the CSV importer (bulk, attributed to the uploader).
"""

from __future__ import annotations

from decimal import Decimal

from .models import AuditAction, AuditSource, Item, ItemAudit

# Only these count as "what changed"; ids and timestamps are noise in a diff.
TRACKED_FIELDS = (
    "name",
    "category",
    "manufacturer",
    "quantity",
    "unit_price",
    "ownership",
    "assigned_to",
    "department",
    "custodian",
)


def _jsonable(value):
    if isinstance(value, Decimal):
        # "1450.00", not 1450.0 - keeps a price diff readable in the JSON column.
        return format(value, "f")
    return value


def snapshot(source: Item | dict) -> dict:
    """Field values from an Item instance or a {field: value} dict, JSON-ready."""
    if isinstance(source, dict):
        return {field: _jsonable(source[field]) for field in TRACKED_FIELDS if field in source}
    return {field: _jsonable(getattr(source, field)) for field in TRACKED_FIELDS}


def diff(before: dict, after: dict) -> dict[str, list]:
    """{field: [old, new]} for every tracked field that actually moved."""
    changes: dict[str, list] = {}
    for field in TRACKED_FIELDS:
        if field not in after:
            continue
        old, new = before.get(field), after[field]
        if old != new:
            changes[field] = [old, new]
    return changes


def record(
    *,
    item: Item,
    action: str,
    actor=None,
    source: str = AuditSource.MANUAL,
    import_job=None,
    changes: dict | None = None,
) -> ItemAudit:
    return ItemAudit.objects.create(
        item=item,
        item_sku=item.sku,
        item_name=item.name,
        action=action,
        source=source,
        actor=actor if getattr(actor, "pk", None) else None,
        actor_email=getattr(actor, "email", "") or "",
        import_job=import_job,
        changes=changes or {},
    )


def entries_for_import(*, rows: list[dict], before: dict[str, Item], after: dict[str, Item], job):
    """Audit rows for one upsert batch: one per creation, one per real change.

    `after` maps SKU to the Item the importer just wrote (used for the FK), `before` to
    what was there previously. Rows whose values did not move are skipped - a re-upload
    of an unchanged file should not invent history.
    """
    entries: list[ItemAudit] = []

    for row in rows:
        sku = row["sku"]
        previous = before.get(sku)
        current = after.get(sku)
        # bulk_create only fills in a pk when the backend can return it; fall back to the
        # row we already had, otherwise the audit entry loses its item link.
        anchor = current if (current is not None and current.pk) else previous

        if previous is None:
            entries.append(
                ItemAudit(
                    item=anchor,
                    item_sku=sku,
                    item_name=row.get("name", ""),
                    action=AuditAction.CREATED,
                    source=AuditSource.IMPORT,
                    actor=job.created_by if job.created_by_id else None,
                    actor_email=job.created_by.email if job.created_by_id else "",
                    import_job=job,
                    changes={},
                )
            )
            continue

        changes = diff(snapshot(previous), snapshot(row))
        if not changes:
            continue

        entries.append(
            ItemAudit(
                item=anchor,
                item_sku=sku,
                item_name=row.get("name", ""),
                action=AuditAction.UPDATED,
                source=AuditSource.IMPORT,
                actor=job.created_by if job.created_by_id else None,
                actor_email=job.created_by.email if job.created_by_id else "",
                import_job=job,
                changes=changes,
            )
        )

    return entries

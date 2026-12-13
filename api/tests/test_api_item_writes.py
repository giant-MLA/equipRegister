"""Hand edits to the register: who can make them, and what the trail looks like."""

import pytest
from django.core.files.base import ContentFile

from imports.models import ImportJob
from imports.services import run_import
from inventory.models import Item, ItemAudit

pytestmark = pytest.mark.django_db

HEADER = (
    "sku,name,category,manufacturer,quantity,unit_price,ownership,assigned_to,department,custodian"
)

GOOD_ROWS = [
    "LT-0001,ThinkPad T14 Gen 4,LAPTOP,Lenovo,12,1450.00,owned,A. Mwangi,IT,A. Mwangi",
    "MN-0042,Dell U2723QE,MONITOR,Dell,3,520.50,leased,B. Otieno,Finance,B. Otieno",
]

ITEM = {
    "sku": "LT-0001",
    "name": "ThinkPad T14 Gen 4",
    "category": "laptop",
    "manufacturer": "Lenovo",
    "quantity": 12,
    "unit_price": "1450.00",
    "ownership": "owned",
    "assigned_to": "A. Mwangi",
    "department": "IT",
    "custodian": "",
}


def make_job(editor, rows) -> ImportJob:
    body = "\n".join([HEADER, *rows]) + "\n"
    job = ImportJob.objects.create(original_filename="items.csv", created_by=editor)
    job.source_file.save("items.csv", ContentFile(body.encode("utf-8")), save=True)
    return job


def test_an_editor_can_add_an_item(editor_client):
    response = editor_client.post("/api/items/", ITEM, format="json")

    assert response.status_code == 201, response.data
    assert response.data["sku"] == "LT-0001"
    assert response.data["category"] == "LAPTOP"
    assert response.data["total_value"] == "17400.00"

    entry = ItemAudit.objects.get()
    assert (entry.action, entry.source) == ("created", "manual")
    assert entry.actor_email == "editor@example.com"
    assert entry.item.sku == "LT-0001"


def test_the_sku_is_upper_cased_on_the_way_in(editor_client):
    editor_client.post("/api/items/", {**ITEM, "sku": "lt-0009"}, format="json")

    assert Item.objects.filter(sku="LT-0009").exists()


def test_a_viewer_cannot_add_an_item(viewer_client):
    response = viewer_client.post("/api/items/", ITEM, format="json")

    assert response.status_code == 403
    assert Item.objects.count() == 0


def test_a_row_without_any_assignment_detail_is_rejected(editor_client):
    payload = {**ITEM, "assigned_to": "", "department": "", "custodian": ""}

    response = editor_client.post("/api/items/", payload, format="json")

    assert response.status_code == 400
    assert "assigned_to" in response.data
    assert Item.objects.count() == 0


def test_a_duplicate_sku_is_rejected(editor_client):
    editor_client.post("/api/items/", ITEM, format="json")

    response = editor_client.post("/api/items/", ITEM, format="json")

    assert response.status_code == 400
    assert "sku" in response.data


def test_a_failed_audit_write_rolls_back_the_item(editor_client, monkeypatch):
    """An unaudited change is worse than a rejected one, so the two commits are one."""
    from inventory import audit as audit_module

    def explode(**kwargs):
        raise RuntimeError("audit table is down")

    monkeypatch.setattr(audit_module, "record", explode)
    editor_client.raise_request_exception = False

    response = editor_client.post("/api/items/", ITEM, format="json")

    assert response.status_code == 500
    assert Item.objects.count() == 0


def test_an_edit_records_only_the_fields_that_moved(editor_client):
    editor_client.post("/api/items/", ITEM, format="json")

    response = editor_client.patch("/api/items/LT-0001/", {"quantity": 99}, format="json")

    assert response.status_code == 200, response.data
    assert response.data["quantity"] == 99

    entry = ItemAudit.objects.get(action="updated")
    assert entry.changes == {"quantity": [12, 99]}
    assert entry.actor_email == "editor@example.com"


def test_an_edit_that_changes_nothing_writes_no_history(editor_client):
    editor_client.post("/api/items/", ITEM, format="json")

    response = editor_client.patch("/api/items/LT-0001/", {"quantity": 12}, format="json")

    assert response.status_code == 200
    assert ItemAudit.objects.filter(action="updated").count() == 0


def test_a_partial_edit_does_not_re_validate_untouched_assignment(editor_client):
    editor_client.post(
        "/api/items/",
        {**ITEM, "department": "", "custodian": ""},
        format="json",
    )

    response = editor_client.patch("/api/items/LT-0001/", {"quantity": 4}, format="json")

    assert response.status_code == 200, response.data


def test_the_sku_cannot_be_changed(editor_client):
    editor_client.post("/api/items/", ITEM, format="json")

    response = editor_client.patch("/api/items/LT-0001/", {"sku": "LT-9999"}, format="json")

    assert response.status_code == 200
    assert response.data["sku"] == "LT-0001"
    assert Item.objects.filter(sku="LT-0001").exists()


def test_a_viewer_cannot_edit_or_delete(viewer_client, editor_client):
    editor_client.post("/api/items/", ITEM, format="json")

    assert (
        viewer_client.patch("/api/items/LT-0001/", {"quantity": 5}, format="json").status_code
        == 403
    )
    assert viewer_client.delete("/api/items/LT-0001/").status_code == 403
    assert Item.objects.count() == 1


def test_deleting_keeps_the_history_and_the_sku(editor_client, viewer_client):
    editor_client.post("/api/items/", ITEM, format="json")

    response = editor_client.delete("/api/items/LT-0001/")

    assert response.status_code == 204
    assert not Item.objects.exists()

    entry = ItemAudit.objects.get(action="deleted")
    assert entry.item_id is None
    assert entry.item_sku == "LT-0001"
    assert entry.item_name == "ThinkPad T14 Gen 4"

    history = viewer_client.get("/api/items/history/", {"sku": "LT-0001"})
    assert history.status_code == 200
    assert history.data["count"] == 2


def test_history_is_newest_first_and_scoped_to_one_sku(editor_client):
    editor_client.post("/api/items/", ITEM, format="json")
    editor_client.post("/api/items/", {**ITEM, "sku": "MN-0042", "name": "Dell"}, format="json")
    editor_client.patch("/api/items/LT-0001/", {"quantity": 5}, format="json")
    editor_client.patch("/api/items/LT-0001/", {"quantity": 6}, format="json")

    response = editor_client.get("/api/items/history/", {"sku": "LT-0001"})

    assert response.status_code == 200
    assert response.data["count"] == 3
    actions = [row["action"] for row in response.data["results"]]
    assert actions == ["updated", "updated", "created"]
    assert response.data["results"][0]["changes"] == {"quantity": [5, 6]}


def test_history_needs_a_sku(editor_client):
    response = editor_client.get("/api/items/history/")

    assert response.status_code == 400
    assert "sku" in response.data


def test_an_import_is_attributed_to_the_uploader(editor):
    job = make_job(editor, GOOD_ROWS)

    run_import(job.pk)

    entries = ItemAudit.objects.filter(source="import")
    assert entries.count() == 2
    assert {entry.action for entry in entries} == {"created"}
    assert {entry.import_job_id for entry in entries} == {job.pk}
    assert {entry.actor_email for entry in entries} == {editor.email}
    assert {entry.item_sku for entry in entries} == {"LT-0001", "MN-0042"}


def test_reimporting_an_unchanged_file_writes_no_new_history(editor):
    run_import(make_job(editor, GOOD_ROWS).pk)

    run_import(make_job(editor, GOOD_ROWS).pk)

    assert ItemAudit.objects.filter(action="updated").count() == 0


def test_an_import_that_changes_a_price_says_so(editor):
    run_import(make_job(editor, GOOD_ROWS).pk)

    changed = [GOOD_ROWS[0].replace(",1450.00,", ",1600.00,"), GOOD_ROWS[1]]
    job = make_job(editor, changed)
    run_import(job.pk)

    entry = ItemAudit.objects.get(action="updated")
    assert entry.item_sku == "LT-0001"
    assert entry.changes == {"unit_price": ["1450.00", "1600.00"]}
    assert entry.import_job_id == job.pk

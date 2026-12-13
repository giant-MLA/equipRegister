import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.utils import timezone

from imports.models import ImportJob, ImportRow, ImportStatus, RowStatus
from imports.services import run_import

pytestmark = pytest.mark.django_db

HEADER = (
    "sku,name,category,manufacturer,quantity,unit_price,ownership,assigned_to,department,custodian"
)


def csv_upload(body: str, name: str = "items.csv") -> SimpleUploadedFile:
    return SimpleUploadedFile(name, body.encode("utf-8"), content_type="text/csv")


@pytest.fixture
def queued(monkeypatch):
    """Capture what the view hands to Celery instead of talking to Redis."""
    calls: list[int] = []
    monkeypatch.setattr("imports.views.run_import_task.delay", calls.append)
    return calls


def test_only_editors_can_upload(viewer_client, queued):
    response = viewer_client.post(
        "/api/imports/", {"file": csv_upload(f"{HEADER}\n")}, format="multipart"
    )

    assert response.status_code == 403
    assert ImportJob.objects.count() == 0
    assert queued == []


def test_editors_get_202_and_a_queued_job(
    editor_client, editor, queued, django_capture_on_commit_callbacks
):
    body = f"{HEADER}\nLT-0001,Laptop,LAPTOP,Lenovo,1,1000.00,owned,A,IT,A\n"

    with django_capture_on_commit_callbacks(execute=True):
        response = editor_client.post(
            "/api/imports/", {"file": csv_upload(body)}, format="multipart"
        )

    assert response.status_code == 202
    assert response.data["status"] == ImportStatus.PENDING
    assert response.data["original_filename"] == "items.csv"
    assert response.data["created_by_email"] == editor.email
    assert response["Location"].endswith(f"/api/imports/{response.data['id']}/")

    job = ImportJob.objects.get(pk=response.data["id"])
    assert job.created_by == editor
    assert job.source_file.read().decode("utf-8").startswith("sku,")
    assert queued == [job.pk]


def test_a_non_csv_upload_is_refused(editor_client, queued):
    upload = SimpleUploadedFile("items.xlsx", b"not,a,csv", content_type="application/vnd.ms-excel")

    response = editor_client.post("/api/imports/", {"file": upload}, format="multipart")

    assert response.status_code == 400
    assert "csv" in str(response.data).lower()
    assert ImportJob.objects.count() == 0


def test_an_empty_file_is_refused(editor_client, queued):
    response = editor_client.post("/api/imports/", {"file": csv_upload("")}, format="multipart")

    assert response.status_code == 400
    assert ImportJob.objects.count() == 0


def test_viewers_can_watch_an_import(editor_client, viewer_client, queued):
    body = f"{HEADER}\nLT-0001,Laptop,LAPTOP,Lenovo,1,1000.00,owned,A,IT,A\n"
    job_id = editor_client.post(
        "/api/imports/", {"file": csv_upload(body)}, format="multipart"
    ).data["id"]

    response = viewer_client.get(f"/api/imports/{job_id}/")

    assert response.status_code == 200
    assert response.data["status"] == ImportStatus.PENDING
    assert response.data["progress_percent"] == 0
    assert response.data["is_finished"] is False


def test_progress_is_visible_through_the_detail_endpoint(editor, viewer_client):
    job = ImportJob.objects.create(original_filename="items.csv", created_by=editor)
    job.source_file.save(
        "items.csv",
        csv_upload(f"{HEADER}\nLT-0001,Laptop,LAPTOP,Lenovo,1,1000.00,owned,A,IT,A\n"),
        save=True,
    )
    run_import(job.pk)

    response = viewer_client.get(f"/api/imports/{job.pk}/")

    assert response.data["status"] == ImportStatus.COMPLETED
    assert response.data["is_finished"] is True
    assert response.data["progress_percent"] == 100
    assert response.data["total_rows"] == 1
    assert response.data["duration_seconds"] >= 0


def test_the_rows_endpoint_lists_rejected_lines(editor, viewer_client):
    job = ImportJob.objects.create(
        original_filename="items.csv",
        created_by=editor,
        status=ImportStatus.REJECTED,
        total_rows=2,
        invalid_rows=2,
        finished_at=timezone.now(),
    )
    ImportRow.objects.create(
        job=job,
        row_number=1,
        sku="XX-1",
        status=RowStatus.INVALID,
        error_message="manufacturer is required",
    )
    ImportRow.objects.create(
        job=job,
        row_number=2,
        sku="XX-2",
        status=RowStatus.INVALID,
        error_message="unit_price is required",
    )

    response = viewer_client.get(f"/api/imports/{job.pk}/rows/", {"status": "invalid"})

    assert response.status_code == 200
    assert response.data["count"] == 2
    assert response.data["results"][0]["row_number"] == 1
    assert response.data["results"][0]["error_message"] == "manufacturer is required"


def test_the_rows_endpoint_filters_by_status(editor, viewer_client):
    job = ImportJob.objects.create(original_filename="items.csv", created_by=editor)
    ImportRow.objects.create(job=job, row_number=1, sku="AA-1", status=RowStatus.VALID)
    ImportRow.objects.create(
        job=job, row_number=2, sku="AA-2", status=RowStatus.INVALID, error_message="nope"
    )

    assert viewer_client.get(f"/api/imports/{job.pk}/rows/").data["count"] == 2
    assert viewer_client.get(f"/api/imports/{job.pk}/rows/", {"status": "valid"}).data["count"] == 1


def test_the_job_list_is_newest_first(editor, viewer_client):
    for name in ["a.csv", "b.csv"]:
        ImportJob.objects.create(original_filename=name, created_by=editor)

    response = viewer_client.get("/api/imports/")

    assert [row["original_filename"] for row in response.data["results"]] == ["b.csv", "a.csv"]


def test_imports_are_not_public(api_client):
    assert api_client.get("/api/imports/").status_code == 401


def test_the_csv_template_matches_the_required_header(viewer_client):
    response = viewer_client.get("/api/imports/template/")

    assert response.status_code == 200
    assert response["Content-Type"].startswith("text/csv")
    assert response.content.decode().splitlines()[0] == HEADER

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile

from imports.models import ImportJob, ImportStatus

# The broker failure only surfaces inside the view when there is no outer
# transaction holding the on_commit callback back, so this module runs in
# autocommit like production does.
pytestmark = pytest.mark.django_db(transaction=True)

HEADER = (
    "sku,name,category,manufacturer,quantity,unit_price,ownership,assigned_to,department,custodian"
)


def explode(job_id):
    raise ConnectionError("broker unreachable")


def test_a_dead_broker_fails_the_job_instead_of_the_request(editor_client, monkeypatch):
    monkeypatch.setattr("imports.views.run_import_task.delay", explode)

    response = editor_client.post(
        "/api/imports/",
        {"file": SimpleUploadedFile("items.csv", f"{HEADER}\n".encode(), content_type="text/csv")},
        format="multipart",
    )

    assert response.status_code == 503
    assert "nothing was imported" in response.data["detail"].lower()

    job = ImportJob.objects.get(pk=response.data["job"])
    assert job.status == ImportStatus.FAILED
    assert "Could not queue" in job.error_message
    assert job.finished_at is not None

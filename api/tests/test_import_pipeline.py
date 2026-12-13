import pytest
from django.contrib.auth import get_user_model
from django.core.files.base import ContentFile

from imports.models import ImportJob, ImportStatus, RowStatus
from imports.services import run_import
from inventory.models import Item

pytestmark = pytest.mark.django_db

HEADER = (
    "sku,name,category,manufacturer,quantity,unit_price,ownership,assigned_to,department,custodian"
)

GOOD_ROWS = [
    "LT-0001,ThinkPad T14 Gen 4,LAPTOP,Lenovo,12,1450.00,owned,A. Mwangi,IT,A. Mwangi",
    "MN-0042,Dell U2723QE,MONITOR,Dell,3,520.50,leased,B. Otieno,Finance,B. Otieno",
]


@pytest.fixture(autouse=True)
def media_root(settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path


@pytest.fixture
def editor(db):
    return get_user_model().objects.create_user(
        email="editor@example.com", password="EditorPass123!", role="editor"
    )


def make_job(editor, rows, header=HEADER) -> ImportJob:
    body = "\n".join([header, *rows]) + "\n"
    job = ImportJob.objects.create(original_filename="items.csv", created_by=editor)
    job.source_file.save("items.csv", ContentFile(body.encode("utf-8")), save=True)
    return job


def bad_row(sku="XX-9999") -> str:
    return f"{sku},Broken Thing,GADGET,,5,,owned,,,"


def test_clean_file_imports_every_row(editor):
    job = make_job(editor, GOOD_ROWS)

    run_import(job.pk)

    job.refresh_from_db()
    assert job.status == ImportStatus.COMPLETED
    assert (job.total_rows, job.valid_rows, job.invalid_rows) == (2, 2, 0)
    assert (job.created_rows, job.updated_rows) == (2, 0)
    assert job.finished_at is not None
    assert Item.objects.count() == 2
    assert job.rows.count() == 2
    assert set(job.rows.values_list("status", flat=True)) == {RowStatus.VALID}

    stored = Item.objects.get(sku="MN-0042")
    assert stored.manufacturer == "Dell"
    assert stored.ownership == "leased"
    assert str(stored.unit_price) == "520.50"


def test_reimporting_the_same_skus_updates_instead_of_duplicating(editor):
    run_import(make_job(editor, GOOD_ROWS).pk)

    changed = [GOOD_ROWS[0].replace(",12,", ",99,"), GOOD_ROWS[1]]
    job = make_job(editor, changed)
    run_import(job.pk)

    job.refresh_from_db()
    assert job.status == ImportStatus.COMPLETED
    # Only row 1 moved; row 2 was already exactly that, so it is unchanged, not updated.
    assert (job.created_rows, job.updated_rows, job.unchanged_rows) == (0, 1, 1)
    assert Item.objects.count() == 2
    assert Item.objects.get(sku="LT-0001").quantity == 99


def test_a_file_with_too_many_bad_rows_imports_nothing(editor, settings):
    settings.IMPORT_MAX_INVALID_RATIO = 0.05
    rows = GOOD_ROWS + [bad_row(f"XX-{index:04d}") for index in range(2)]  # 2 of 4 = 50%
    job = make_job(editor, rows)

    run_import(job.pk)

    job.refresh_from_db()
    assert job.status == ImportStatus.REJECTED
    assert Item.objects.count() == 0
    assert job.invalid_rows == 2
    assert job.invalid_ratio == pytest.approx(0.5)
    assert "Nothing was imported" in job.rejection_reason
    # The rejected rows are still on record, so the user can see what was wrong.
    assert job.rows.filter(status=RowStatus.INVALID).count() == 2
    assert job.rows.filter(status=RowStatus.INVALID).first().error_message


def test_a_few_bad_rows_import_the_rest_and_say_so(editor, settings):
    settings.IMPORT_MAX_INVALID_RATIO = 0.05
    good = [
        f"LT-{index:04d},Laptop {index},LAPTOP,Lenovo,1,1000.00,owned,A,IT,A" for index in range(40)
    ]
    job = make_job(editor, [*good, bad_row()])  # 1 of 41 = 2.4%

    run_import(job.pk)

    job.refresh_from_db()
    assert job.status == ImportStatus.COMPLETED_WITH_ERRORS
    assert job.created_rows == 40
    assert job.invalid_rows == 1
    assert Item.objects.count() == 40


def test_a_file_missing_a_required_column_is_rejected_before_any_row_work(editor):
    header = HEADER.replace("manufacturer,", "")
    job = make_job(editor, ["LT-0001,Laptop,LAPTOP,1,1000.00,owned,A,IT,A"], header=header)

    run_import(job.pk)

    job.refresh_from_db()
    assert job.status == ImportStatus.REJECTED
    assert "manufacturer" in job.rejection_reason
    assert job.rows.count() == 0
    assert Item.objects.count() == 0


def test_a_header_only_file_is_rejected(editor):
    job = make_job(editor, [])

    run_import(job.pk)

    job.refresh_from_db()
    assert job.status == ImportStatus.REJECTED
    assert "no data rows" in job.rejection_reason


def test_extra_columns_are_ignored(editor):
    header = HEADER + ",notes,serial"
    rows = ["LT-0001,Laptop,LAPTOP,Lenovo,1,1000.00,owned,A,IT,A,spare,SN123"]
    job = make_job(editor, rows, header=header)

    run_import(job.pk)

    job.refresh_from_db()
    assert job.status == ImportStatus.COMPLETED
    assert Item.objects.get(sku="LT-0001").manufacturer == "Lenovo"


def test_a_finished_job_is_not_processed_twice(editor):
    job = make_job(editor, GOOD_ROWS)
    run_import(job.pk)
    first_created = ImportJob.objects.get(pk=job.pk).created_rows

    run_import(job.pk)

    job.refresh_from_db()
    assert job.created_rows == first_created
    assert Item.objects.count() == 2


def test_the_celery_task_runs_the_same_pipeline(editor):
    from imports.tasks import run_import_task

    job = make_job(editor, GOOD_ROWS)

    result = run_import_task.apply(args=[job.pk]).get()

    assert result == ImportStatus.COMPLETED
    assert Item.objects.count() == 2

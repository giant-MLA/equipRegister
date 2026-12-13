from django.conf import settings
from django.db import models

from inventory.models import normalize_sku


class ImportStatus(models.TextChoices):
    PENDING = "pending", "Pending"
    VALIDATING = "validating", "Checking rows"
    IMPORTING = "importing", "Writing items"
    COMPLETED = "completed", "Completed"
    COMPLETED_WITH_ERRORS = "completed_with_errors", "Completed with rejected rows"
    REJECTED = "rejected", "Rejected - nothing imported"
    FAILED = "failed", "Failed"


TERMINAL_STATUSES = frozenset(
    {
        ImportStatus.COMPLETED,
        ImportStatus.COMPLETED_WITH_ERRORS,
        ImportStatus.REJECTED,
        ImportStatus.FAILED,
    }
)


class RowStatus(models.TextChoices):
    VALID = "valid", "Valid"
    INVALID = "invalid", "Invalid"


class ImportJob(models.Model):
    """One uploaded CSV, plus the counters the UI polls while it runs."""

    source_file = models.FileField(upload_to="imports/%Y/%m/", max_length=255)
    original_filename = models.CharField(max_length=255)

    # SHA-256 of the uploaded bytes. The upload endpoint refuses a file it has already
    # taken, because re-importing an older export silently reverts newer changes.
    file_sha256 = models.CharField(max_length=64, blank=True, db_index=True)

    status = models.CharField(
        max_length=24,
        choices=ImportStatus.choices,
        default=ImportStatus.PENDING,
        db_index=True,
    )

    total_rows = models.PositiveIntegerField(default=0)
    processed_rows = models.PositiveIntegerField(default=0)
    valid_rows = models.PositiveIntegerField(default=0)
    invalid_rows = models.PositiveIntegerField(default=0)
    created_rows = models.PositiveIntegerField(default=0)
    updated_rows = models.PositiveIntegerField(default=0)
    # Rows the file matched by SKU but left exactly as they were. Reported separately
    # because "200,000 updated" for an import that moved nothing is how a stale re-upload
    # hides among real work.
    unchanged_rows = models.PositiveIntegerField(default=0)

    # Share of rows that failed validation, and why the file was turned away.
    invalid_ratio = models.FloatField(null=True, blank=True)
    rejection_reason = models.TextField(blank=True)
    error_message = models.TextField(blank=True)

    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="import_jobs",
    )

    created_at = models.DateTimeField(auto_now_add=True)
    started_at = models.DateTimeField(null=True, blank=True)
    finished_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        # -id breaks the tie: two jobs created within the same clock tick (Windows timers
        # are coarse) would otherwise come back in whatever order the planner felt like.
        ordering = ["-created_at", "-id"]
        verbose_name = "import job"
        verbose_name_plural = "import jobs"
        indexes = [models.Index(fields=["status", "-created_at"], name="import_status_created_idx")]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(processed_rows__lte=models.F("total_rows"))
                | models.Q(total_rows=0),
                name="import_processed_within_total",
            )
        ]

    def __str__(self) -> str:
        return f"#{self.pk} {self.original_filename} ({self.status})"

    @property
    def is_finished(self) -> bool:
        return self.status in TERMINAL_STATUSES

    @property
    def progress_percent(self) -> int:
        if self.status in TERMINAL_STATUSES:
            return 100
        if not self.total_rows:
            return 0
        return min(99, int(self.processed_rows * 100 / self.total_rows))

    @property
    def duration_seconds(self) -> float | None:
        if not self.started_at or not self.finished_at:
            return None
        return round((self.finished_at - self.started_at).total_seconds(), 3)


class ImportRow(models.Model):
    """The per-row verdict of the CSV check - one row per data line in the file."""

    job = models.ForeignKey(ImportJob, on_delete=models.CASCADE, related_name="rows")
    row_number = models.PositiveIntegerField(help_text="Data row index, header excluded.")
    sku = models.CharField(max_length=64, blank=True)

    status = models.CharField(max_length=8, choices=RowStatus.choices, db_index=True)
    error_message = models.TextField(blank=True)
    # The offending line as read, so the user can see exactly what was rejected.
    raw = models.JSONField(default=dict, blank=True)

    class Meta:
        ordering = ["row_number"]
        verbose_name = "import row"
        verbose_name_plural = "import rows"
        constraints = [
            models.UniqueConstraint(fields=["job", "row_number"], name="unique_row_per_job"),
        ]
        indexes = [models.Index(fields=["job", "status"], name="import_row_job_status_idx")]

    def __str__(self) -> str:
        return f"row {self.row_number} ({self.status})"

    def save(self, *args, **kwargs):
        self.sku = normalize_sku(self.sku)[:64]
        super().save(*args, **kwargs)

from django.conf import settings
from rest_framework import serializers

from .models import ImportJob, ImportRow


class ImportJobSerializer(serializers.ModelSerializer):
    created_by_email = serializers.EmailField(source="created_by.email", read_only=True)
    progress_percent = serializers.IntegerField(read_only=True)
    is_finished = serializers.BooleanField(read_only=True)
    duration_seconds = serializers.FloatField(read_only=True)

    class Meta:
        model = ImportJob
        fields = [
            "id",
            "original_filename",
            "status",
            "total_rows",
            "processed_rows",
            "valid_rows",
            "invalid_rows",
            "created_rows",
            "updated_rows",
            "unchanged_rows",
            "invalid_ratio",
            "progress_percent",
            "is_finished",
            "duration_seconds",
            "rejection_reason",
            "error_message",
            "created_by_email",
            "created_at",
            "started_at",
            "finished_at",
        ]
        read_only_fields = fields


class ImportJobCreateSerializer(serializers.Serializer):
    """Multipart upload body: one CSV file."""

    file = serializers.FileField(
        help_text="CSV carrying sku, name, category, manufacturer, quantity, unit_price, "
        "ownership and at least one of assigned_to, department, custodian."
    )

    def validate_file(self, value):
        name = (value.name or "").lower()
        if not name.endswith(".csv"):
            raise serializers.ValidationError("Upload a .csv file.")
        if value.size == 0:
            raise serializers.ValidationError("The file is empty.")
        limit = settings.IMPORT_MAX_FILE_BYTES
        if value.size > limit:
            raise serializers.ValidationError(
                f"The file is larger than {limit // (1024 * 1024)} MB."
            )
        return value


class ImportRowSerializer(serializers.ModelSerializer):
    class Meta:
        model = ImportRow
        fields = ["row_number", "sku", "status", "error_message", "raw"]
        read_only_fields = fields

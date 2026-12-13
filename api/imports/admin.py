from django.contrib import admin

from .models import ImportJob, ImportRow


class ImportRowInline(admin.TabularInline):
    model = ImportRow
    extra = 0
    can_delete = False
    fields = ["row_number", "sku", "status", "error_message"]
    readonly_fields = fields
    ordering = ["row_number"]

    def has_add_permission(self, request, obj=None):
        return False


@admin.register(ImportJob)
class ImportJobAdmin(admin.ModelAdmin):
    list_display = [
        "id",
        "original_filename",
        "status",
        "total_rows",
        "valid_rows",
        "invalid_rows",
        "created_rows",
        "updated_rows",
        "created_by",
        "created_at",
    ]
    list_filter = ["status", "created_at"]
    search_fields = ["original_filename", "created_by__email"]
    readonly_fields = [
        "source_file",
        "original_filename",
        "status",
        "total_rows",
        "processed_rows",
        "valid_rows",
        "invalid_rows",
        "created_rows",
        "updated_rows",
        "invalid_ratio",
        "rejection_reason",
        "error_message",
        "created_by",
        "created_at",
        "started_at",
        "finished_at",
    ]
    inlines = [ImportRowInline]

    def has_add_permission(self, request):
        return False


@admin.register(ImportRow)
class ImportRowAdmin(admin.ModelAdmin):
    list_display = ["job", "row_number", "sku", "status", "error_message"]
    list_filter = ["status"]
    search_fields = ["sku", "error_message"]
    ordering = ["-job_id", "row_number"]

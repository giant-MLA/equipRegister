from django.contrib import admin

from .models import Item, ItemAudit


@admin.register(Item)
class ItemAdmin(admin.ModelAdmin):
    list_display = [
        "sku",
        "name",
        "category",
        "manufacturer",
        "quantity",
        "unit_price",
        "ownership",
    ]
    list_filter = ["category", "ownership", "manufacturer"]
    search_fields = ["sku", "name", "manufacturer"]
    ordering = ["sku"]
    list_per_page = 50
    readonly_fields = ["created_at", "updated_at"]


@admin.register(ItemAudit)
class ItemAuditAdmin(admin.ModelAdmin):
    """Read-only by design: an audit row that can be edited is not an audit row."""

    list_display = ["created_at", "action", "source", "item_sku", "actor_email"]
    list_filter = ["action", "source"]
    search_fields = ["item_sku", "item_name", "actor_email"]
    ordering = ["-created_at"]
    date_hierarchy = "created_at"
    list_per_page = 100

    def has_add_permission(self, request) -> bool:
        return False

    def has_change_permission(self, request, obj=None) -> bool:
        return False

    def has_delete_permission(self, request, obj=None) -> bool:
        return False

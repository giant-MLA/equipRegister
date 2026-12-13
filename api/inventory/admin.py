from django.contrib import admin

from .models import Item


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

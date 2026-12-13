from rest_framework import serializers

from .models import Item


class ItemSerializer(serializers.ModelSerializer):
    total_value = serializers.DecimalField(
        max_digits=16, decimal_places=2, read_only=True, help_text="unit_price x quantity"
    )

    class Meta:
        model = Item
        fields = [
            "id",
            "sku",
            "name",
            "category",
            "manufacturer",
            "quantity",
            "unit_price",
            "ownership",
            "assigned_to",
            "department",
            "custodian",
            "total_value",
            "created_at",
            "updated_at",
        ]
        read_only_fields = fields


class CategorySerializer(serializers.Serializer):
    """One row of the category filter list."""

    category = serializers.CharField()
    count = serializers.IntegerField()

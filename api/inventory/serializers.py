from django.core.validators import RegexValidator
from rest_framework import serializers
from rest_framework.validators import UniqueValidator

from .models import ASSIGNMENT_FIELDS, SKU_PATTERN, Item, ItemAudit


class SkuField(serializers.CharField):
    """Upper-cases input before validating it.

    Without this, 'lt-0001' fails the SKU regex before a normalising validate_sku hook
    ever runs, and the importer would accept codes the API rejects.
    """

    def to_internal_value(self, data):
        value = super().to_internal_value((data or "").strip().upper())
        RegexValidator(SKU_PATTERN, "SKU must be up to 64 characters: letters, digits, . _ -")(
            value
        )
        return value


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


class ItemWriteSerializer(serializers.ModelSerializer):
    """Creating an item by hand. Same rules the CSV importer applies to a row."""

    sku = SkuField(
        validators=[
            UniqueValidator(
                queryset=Item.objects.all(),
                message="An item with this SKU already exists.",
            )
        ],
        help_text="Unique item code, stored upper-case.",
    )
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
        read_only_fields = ["id", "total_value", "created_at", "updated_at"]

    def validate_category(self, value: str) -> str:
        return (value or "").strip().upper()

    def validate_name(self, value: str) -> str:
        return (value or "").strip()

    def validate_manufacturer(self, value: str) -> str:
        return (value or "").strip()

    def validate_ownership(self, value: str) -> str:
        return (value or "").strip().lower()

    def validate(self, attrs):
        instance = self.instance
        filled = {
            field: (
                attrs.get(field, getattr(instance, field, "") if instance else "") or ""
            ).strip()
            for field in ASSIGNMENT_FIELDS
        }
        if not any(filled.values()):
            raise serializers.ValidationError(
                {"assigned_to": "Fill in at least one of assigned_to, department or custodian."}
            )
        return attrs


class ItemUpdateSerializer(ItemWriteSerializer):
    """Editing an item. The SKU is the identity, so it does not change here."""

    sku = SkuField(read_only=True)

    class Meta(ItemWriteSerializer.Meta):
        read_only_fields = ["id", "sku", "total_value", "created_at", "updated_at"]


class ItemAuditSerializer(serializers.ModelSerializer):
    actor = serializers.EmailField(source="actor_email", read_only=True)

    class Meta:
        model = ItemAudit
        fields = [
            "id",
            "item_sku",
            "item_name",
            "action",
            "source",
            "actor",
            "import_job",
            "changes",
            "created_at",
        ]
        read_only_fields = fields


class CategorySerializer(serializers.Serializer):
    """One row of the category filter list."""

    category = serializers.CharField()
    count = serializers.IntegerField()

from django.core.validators import RegexValidator
from django.db import models
from django.db.models import Q

# SKUs are uppercased codes: LT-0001, MN-0042, PH-0007.
SKU_PATTERN = r"^[A-Z0-9][A-Z0-9._-]{0,63}$"


def normalize_sku(value: str | None) -> str:
    """The register treats SKUs case-insensitively; stored form is upper-case."""
    return (value or "").strip().upper()


class Ownership(models.TextChoices):
    """How the company came to hold the item - always known, so always required."""

    OWNED = "owned", "Owned"
    LEASED = "leased", "Leased"
    RENTED = "rented", "Rented"
    BORROWED = "borrowed", "Borrowed"


class ItemQuerySet(models.QuerySet):
    def search(self, term: str):
        term = (term or "").strip()
        if not term:
            return self
        return self.filter(
            Q(sku__icontains=term)
            | Q(name__icontains=term)
            | Q(category__icontains=term)
            | Q(manufacturer__icontains=term)
        )

    def in_category(self, category: str):
        category = (category or "").strip()
        if not category:
            return self
        return self.filter(category__iexact=category)

    def with_ownership(self, ownership: str):
        if not ownership:
            return self
        return self.filter(ownership=ownership)


class Item(models.Model):
    """One row of the equipment register."""

    sku = models.CharField(
        max_length=64,
        unique=True,
        validators=[RegexValidator(SKU_PATTERN, "SKU must be upper-case letters, digits, . _ -")],
        help_text="Unique item code, stored upper-case.",
    )
    name = models.CharField(max_length=255)
    category = models.CharField(max_length=64, db_index=True)
    manufacturer = models.CharField(max_length=128)
    quantity = models.PositiveIntegerField(default=0)
    unit_price = models.DecimalField(max_digits=12, decimal_places=2)

    ownership = models.CharField(max_length=16, choices=Ownership.choices)

    # Assignment details: who is answerable for the item. At least one is required.
    assigned_to = models.CharField(max_length=150, blank=True)
    department = models.CharField(max_length=128, blank=True)
    custodian = models.CharField(max_length=128, blank=True)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    objects = ItemQuerySet.as_manager()

    class Meta:
        ordering = ["sku"]
        verbose_name = "item"
        verbose_name_plural = "items"
        indexes = [
            models.Index(fields=["category", "sku"], name="item_category_sku_idx"),
            models.Index(fields=["ownership"], name="item_ownership_idx"),
        ]
        constraints = [
            models.CheckConstraint(
                condition=Q(unit_price__gte=0),
                name="item_unit_price_non_negative",
            ),
            models.CheckConstraint(
                condition=~Q(assigned_to="", department="", custodian=""),
                name="item_has_assignment",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.sku} {self.name}"

    def save(self, *args, **kwargs):
        self.sku = normalize_sku(self.sku)
        super().save(*args, **kwargs)

    @property
    def total_value(self):
        return self.unit_price * self.quantity

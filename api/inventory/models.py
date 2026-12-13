from django.conf import settings
from django.core.validators import RegexValidator
from django.db import models
from django.db.models import Q

# SKUs are uppercased codes: LT-0001, MN-0042, PH-0007.
SKU_PATTERN = r"^[A-Z0-9][A-Z0-9._-]{0,63}$"


def normalize_sku(value: str | None) -> str:

    return (value or "").strip().upper()


class Ownership(models.TextChoices):
    OWNED = "owned", "Owned"
    LEASED = "leased", "Leased"
    RENTED = "rented", "Rented"
    BORROWED = "borrowed", "Borrowed"


# Who is answerable for the item: at least one of these must be filled in.
ASSIGNMENT_FIELDS = ("assigned_to", "department", "custodian")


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


class AuditAction(models.TextChoices):
    CREATED = "created", "Created"
    UPDATED = "updated", "Updated"
    DELETED = "deleted", "Deleted"


class AuditSource(models.TextChoices):
    MANUAL = "manual", "Entered in the app"
    IMPORT = "import", "CSV import"


class ItemAudit(models.Model):
    """One change to one item: who did it, when, and which fields moved.

    The item reference can go away (delete) but the trail should not, so the SKU and
    name are copied onto the row and the actor's email is kept alongside the FK.
    """

    item = models.ForeignKey(
        Item, null=True, blank=True, on_delete=models.SET_NULL, related_name="audit_entries"
    )
    item_sku = models.CharField(max_length=64, db_index=True)
    item_name = models.CharField(max_length=255, blank=True)

    action = models.CharField(max_length=16, choices=AuditAction.choices)
    source = models.CharField(
        max_length=16, choices=AuditSource.choices, default=AuditSource.MANUAL
    )

    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="item_audits",
    )
    actor_email = models.EmailField(blank=True)
    import_job = models.ForeignKey(
        "imports.ImportJob",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="item_audits",
    )

    # {"unit_price": ["1450.00", "1600.00"]} - old and new, as JSON-safe strings.
    changes = models.JSONField(default=dict, blank=True)

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-id"]
        indexes = [models.Index(fields=["item_sku", "-created_at"], name="item_audit_sku_idx")]

    def __str__(self) -> str:
        who = self.actor_email or "system"
        return f"{self.action} {self.item_sku} by {who}"

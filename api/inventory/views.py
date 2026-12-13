from django.db import transaction
from django.db.models import Count
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema, extend_schema_view
from rest_framework import serializers, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from accounts.permissions import IsEditorOrReadOnly

from . import audit
from .models import AuditAction, Item, ItemAudit, normalize_sku
from .serializers import (
    CategorySerializer,
    ItemAuditSerializer,
    ItemSerializer,
    ItemUpdateSerializer,
    ItemWriteSerializer,
)

ORDERING_FIELDS = frozenset(
    {"sku", "name", "category", "manufacturer", "quantity", "unit_price", "ownership", "updated_at"}
)

FILTER_PARAMETERS = [
    OpenApiParameter(
        "search",
        OpenApiTypes.STR,
        description="Case-insensitive match on SKU, name, category or manufacturer.",
    ),
    OpenApiParameter(
        "category", OpenApiTypes.STR, description="Exact category (case-insensitive)."
    ),
    OpenApiParameter(
        "ownership", OpenApiTypes.STR, description="owned | leased | rented | borrowed"
    ),
    OpenApiParameter(
        "ordering",
        OpenApiTypes.STR,
        description="One of: "
        + ", ".join(sorted(ORDERING_FIELDS))
        + " (prefix with - to reverse).",
    ),
]


@extend_schema_view(
    list=extend_schema(parameters=FILTER_PARAMETERS, summary="List and search equipment"),
    retrieve=extend_schema(summary="One item, by SKU"),
    create=extend_schema(summary="Add an item by hand (editor)"),
    partial_update=extend_schema(summary="Edit an item (editor). The SKU cannot change."),
    destroy=extend_schema(summary="Delete an item (editor). Its history is kept."),
)
class ItemViewSet(viewsets.ModelViewSet):
    """The register. Everyone signed in can read; editors can add, edit and delete.

    CSV import is the normal way in; these endpoints exist so a one-off correction does
    not need a spreadsheet. Every write lands in ItemAudit.
    """

    serializer_class = ItemSerializer
    permission_classes = [IsEditorOrReadOnly]
    lookup_field = "sku"
    lookup_value_regex = "[^/]+"
    http_method_names = ["get", "post", "patch", "delete", "head", "options"]

    def get_serializer_class(self):
        if self.action == "create":
            return ItemWriteSerializer
        if self.action == "partial_update":
            return ItemUpdateSerializer
        if self.action == "history":
            return ItemAuditSerializer
        return ItemSerializer

    # The item write and its audit row commit together, or not at all: an unaudited
    # change is worse than a rejected one.
    @transaction.atomic
    def perform_create(self, serializer):
        item = serializer.save()
        audit.record(item=item, action=AuditAction.CREATED, actor=self.request.user)

    @transaction.atomic
    def perform_update(self, serializer):
        before = audit.snapshot(serializer.instance)
        item = serializer.save()
        changes = audit.diff(before, audit.snapshot(item))
        if changes:
            audit.record(
                item=item,
                action=AuditAction.UPDATED,
                actor=self.request.user,
                changes=changes,
            )

    @transaction.atomic
    def perform_destroy(self, instance):
        audit.record(item=instance, action=AuditAction.DELETED, actor=self.request.user)
        instance.delete()

    def get_object(self):
        if "sku" in self.kwargs:
            self.kwargs["sku"] = self.kwargs["sku"].strip().upper()
        return super().get_object()

    def get_queryset(self):
        queryset = Item.objects.all()
        params = self.request.query_params

        queryset = queryset.search(params.get("search", ""))
        queryset = queryset.in_category(params.get("category", ""))
        queryset = queryset.with_ownership(params.get("ownership", ""))

        ordering = (params.get("ordering") or "").strip()
        field = ordering.lstrip("-")
        if field in ORDERING_FIELDS:
            return queryset.order_by(ordering)
        return queryset.order_by("sku")

    @extend_schema(
        responses=CategorySerializer(many=True),
        summary="Distinct categories with item counts, for the filter dropdown",
    )
    @action(detail=False, methods=["get"])
    def categories(self, request):
        rows = Item.objects.values("category").annotate(count=Count("id")).order_by("category")
        return Response(list(rows))

    @extend_schema(
        parameters=[
            OpenApiParameter("sku", OpenApiTypes.STR, description="The item's SKU."),
        ],
        responses=ItemAuditSerializer(many=True),
        summary="Change history for one SKU, newest first (still readable after a delete)",
    )
    @action(detail=False, methods=["get"], url_path="history")
    def history(self, request):
        sku = normalize_sku(request.query_params.get("sku", ""))
        if not sku:
            raise serializers.ValidationError({"sku": "Pass the item's SKU as ?sku=."})

        queryset = ItemAudit.objects.filter(item_sku=sku)
        page = self.paginate_queryset(queryset)
        if page is None:
            return Response(ItemAuditSerializer(queryset, many=True).data)
        return self.get_paginated_response(ItemAuditSerializer(page, many=True).data)

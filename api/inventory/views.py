from django.db.models import Count
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema, extend_schema_view
from rest_framework import mixins, viewsets
from rest_framework.decorators import action
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from .models import Item
from .serializers import CategorySerializer, ItemSerializer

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
)
class ItemViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    """Read-only: the register is populated by CSV import, not by hand."""

    serializer_class = ItemSerializer
    permission_classes = [IsAuthenticated]
    lookup_field = "sku"
    lookup_value_regex = "[^/]+"
    http_method_names = ["get", "head", "options"]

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

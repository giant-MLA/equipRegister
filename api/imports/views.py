import hashlib
import logging

from django.db import transaction
from django.http import HttpResponse
from django.utils import timezone
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema, extend_schema_view
from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from accounts.permissions import IsEditor

from .models import TERMINAL_STATUSES, ImportJob, ImportStatus, RowStatus
from .parsing import CANONICAL_COLUMNS
from .serializers import ImportJobCreateSerializer, ImportJobSerializer, ImportRowSerializer
from .tasks import run_import_task

logger = logging.getLogger(__name__)

TEMPLATE_EXAMPLE = [
    "LT-0001,ThinkPad T14 Gen 4,LAPTOP,Lenovo,12,1450.00,owned,A. Mwangi,IT,A. Mwangi",
    "MN-0042,Dell U2723QE,MONITOR,Dell,3,520.50,leased,B. Otieno,Finance,B. Otieno",
]


@extend_schema_view(
    create=extend_schema(
        request=ImportJobCreateSerializer,
        responses={202: ImportJobSerializer, 409: None},
        summary="Upload a CSV - the import runs in the background",
        description=(
            "The same bytes cannot be imported twice: an exact re-upload is refused with 409 "
            "because it would revert whatever changed since that file first ran. Pass "
            "`allow_reimport=true` to override."
        ),
    ),
    list=extend_schema(summary="Recent imports, newest first"),
    retrieve=extend_schema(summary="One import, for polling progress"),
)
class ImportJobViewSet(
    mixins.CreateModelMixin,
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    viewsets.GenericViewSet,
):
    serializer_class = ImportJobSerializer
    queryset = ImportJob.objects.select_related("created_by").all()
    http_method_names = ["get", "post", "head", "options"]

    def get_permissions(self):
        if self.action == "create":
            return [IsEditor()]
        return [IsAuthenticated()]

    def get_serializer_class(self):
        if self.action == "create":
            return ImportJobCreateSerializer
        return ImportJobSerializer

    @staticmethod
    def _reimport_allowed(request) -> bool:
        raw = request.query_params.get("allow_reimport") or request.data.get("allow_reimport")
        return str(raw).strip().lower() in {"1", "true", "yes", "on"}

    @staticmethod
    def _clash_body(clash: ImportJob) -> dict:
        when = timezone.localtime(clash.created_at).strftime("%d %b %Y %H:%M")
        uploader = clash.created_by.email if clash.created_by_id else "someone"
        if not clash.is_finished:
            detail = (
                f"This exact file is already being imported (job #{clash.pk}, started {when} "
                f"by {uploader}). Nothing was uploaded - wait for that one to finish."
            )
        else:
            detail = (
                f"This exact file was already imported on {when} by {uploader} "
                f"({clash.created_rows} created, {clash.updated_rows} updated, "
                f"{clash.unchanged_rows} unchanged, {clash.invalid_rows} rejected). Running it "
                "again would put those values back over anything changed since, so nothing was "
                "imported. Upload it again with allow_reimport=true if that is really what you "
                "want."
            )
        return {"detail": detail, "previous_job": clash.pk, "allow_reimport": True}

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        upload = serializer.validated_data["file"]

        # Fingerprint the bytes before they are stored, so an old export cannot be replayed
        # over newer data by accident. Hashing while streaming keeps a 50 MB file out of RAM.
        digest = hashlib.sha256()
        for chunk in upload.chunks():
            digest.update(chunk)
        upload.seek(0)
        fingerprint = digest.hexdigest()

        if not self._reimport_allowed(request):
            same = ImportJob.objects.filter(file_sha256=fingerprint).select_related("created_by")
            # Prefer the run that is still going, else the first time these bytes arrived:
            # that is the one whose counts explain what the file did.
            first = (
                same.exclude(status__in=TERMINAL_STATUSES).order_by("created_at", "id").first()
                or same.order_by("created_at", "id").first()
            )
            if first is not None:
                return Response(self._clash_body(first), status=status.HTTP_409_CONFLICT)

        job = ImportJob.objects.create(
            original_filename=(upload.name or "upload.csv")[:255],
            created_by=request.user,
            file_sha256=fingerprint,
        )
        job.source_file.save(upload.name, upload, save=True)

        # Only hand the job to a worker once the row is visible to other connections.
        try:
            transaction.on_commit(lambda: run_import_task.delay(job.pk))
        except Exception as exc:  # noqa: BLE001 - a dead broker must not look like a crash
            logger.exception("could not queue import job %s", job.pk)
            job.status = ImportStatus.FAILED
            job.error_message = f"Could not queue the import: {type(exc).__name__}"
            job.finished_at = timezone.now()
            job.save(update_fields=["status", "error_message", "finished_at"])
            return Response(
                {
                    "detail": "The import could not be queued, so nothing was imported. "
                    "Try again once the background worker is running.",
                    "job": job.pk,
                },
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )

        body = ImportJobSerializer(job).data
        headers = {"Location": request.build_absolute_uri(f"/api/imports/{job.pk}/")}
        return Response(body, status=status.HTTP_202_ACCEPTED, headers=headers)

    @extend_schema(
        parameters=[
            OpenApiParameter(
                "status",
                OpenApiTypes.STR,
                description="valid | invalid - omit for every row",
            )
        ],
        responses=ImportRowSerializer(many=True),
        summary="Per-row verdicts for one import",
    )
    @action(detail=True, methods=["get"])
    def rows(self, request, pk=None):
        job = self.get_object()
        queryset = job.rows.all()
        status_filter = request.query_params.get("status")
        if status_filter in RowStatus.values:
            queryset = queryset.filter(status=status_filter)
        page = self.paginate_queryset(queryset)
        data = ImportRowSerializer(page, many=True).data
        return self.get_paginated_response(data)

    @extend_schema(
        responses={(200, "text/csv"): OpenApiTypes.STR},
        summary="Empty CSV with the required header plus two example rows",
    )
    @action(detail=False, methods=["get"], url_path="template")
    def template(self, request):
        body = ",".join(CANONICAL_COLUMNS) + "\n" + "\n".join(TEMPLATE_EXAMPLE) + "\n"
        response = HttpResponse(body, content_type="text/csv")
        response["Content-Disposition"] = 'attachment; filename="equipment-import-template.csv"'
        return response

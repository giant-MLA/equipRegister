from django.db import connection
from django.http import JsonResponse


def health(request):
    """Liveness + database readiness, used by compose healthchecks."""
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
            cursor.fetchone()
        database_ok = True
    except Exception:  # noqa: BLE001 - any failure means "not ready"
        database_ok = False

    return JsonResponse(
        {"status": "ok" if database_ok else "degraded", "database": database_ok},
        status=200 if database_ok else 503,
    )

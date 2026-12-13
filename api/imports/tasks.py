import logging

from celery import shared_task

from .services import run_import

logger = logging.getLogger(__name__)


@shared_task(bind=True, name="imports.run_import", max_retries=0)
def run_import_task(self, job_id: int) -> str:
    """Hand a queued upload to the import pipeline, on a worker, off the request."""
    job = run_import(job_id)
    return job.status

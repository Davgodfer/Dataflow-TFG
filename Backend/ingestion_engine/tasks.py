"""
Celery tasks for the ingestion engine.

       dry_run=False (Step 4 real import) is dispatched here as a background task.
"""
import logging

from celery import shared_task

from .management.commands.cleanup_staging import perform_cleanup
from .models.import_job import ImportJob
from .services.import_executor import ImportExecutor

logger = logging.getLogger(__name__)

@shared_task(bind=True, max_retries=0, name='ingestion_engine.run_import_job')
def run_import_job(self, job_id: str) -> dict:
    """
    Execute a confirmed import job in the background.

    ImportExecutor.execute() already handles:
      - Setting job.status = 'importing' at the start
      - Setting job.status = 'completed' / 'failed' at the end
      - Persisting all row-level errors

    So this task only needs to call execute() and let any exception propagate
    so Celery marks the task as FAILURE (the job DB state is already 'failed').
    """
    try:
        job = ImportJob.objects.get(id=job_id)
    except ImportJob.DoesNotExist:
        logger.error(f"run_import_job: job {job_id} not found in DB")
        raise

    logger.info(f"Starting import task for job {job_id}")
    executor = ImportExecutor()
    result = executor.execute(job, dry_run=False)
    logger.info(
        f"Import task completed for job {job_id}: "
        f"{result.imported_rows} rows, {result.error_rows} errors"
    )
    return {
        'job_id': job_id,
        'status': result.status,
        'imported_rows': result.imported_rows,
        'error_rows': result.error_rows,
    }

@shared_task(bind=True, max_retries=2, default_retry_delay=300,
             name='ingestion_engine.cleanup_staging_task')
def cleanup_staging_task(self, days: int = 30) -> dict:
    """
    Limpieza periódica de tablas staging — invocada por Celery beat.

    Reutiliza `perform_cleanup()` del management command para no duplicar lógica.
    Reintenta hasta 2 veces si falla (p. ej. BD temporalmente caída), con 5 min de espera.

    Args:
        days: jobs completados hace más de N días (default 30).

    Returns:
        El mismo dict que devuelve `perform_cleanup()`.
    """
    logger.info(f"cleanup_staging_task started (days={days})")
    try:
        result = perform_cleanup(days=days, dry_run=False)
    except Exception as exc:
        logger.exception(f"cleanup_staging_task failed: {exc}")
        raise self.retry(exc=exc)

    logger.info(
        f"cleanup_staging_task done: {result['jobs_processed']} jobs procesados, "
        f"{result['rows_deleted']} filas eliminadas, "
        f"{result['tables_skipped']} tablas inexistentes."
    )
    return result

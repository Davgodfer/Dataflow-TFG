"""
Management command + función reutilizable: cleanup_staging

Elimina filas de las tablas `<tabla>_staging` para los ImportJob completados hace más
de N días. Evita el crecimiento ilimitado de las tablas de staging tras los merges
satisfactorios.

La lógica vive en `perform_cleanup(days, dry_run)` para poder reusarse desde:
  - este management command (`python manage.py cleanup_staging --days 30`)
  - la tarea Celery beat (`ingestion_engine.tasks.cleanup_staging_task`)

Uso CLI:
    python manage.py cleanup_staging             # default: --days 30
    python manage.py cleanup_staging --days 7
    python manage.py cleanup_staging --days 0    # limpia TODO staging de jobs completed
    python manage.py cleanup_staging --dry-run   # muestra qué se borraría
"""
import logging
from datetime import timedelta

import psycopg2
from decouple import config
from django.core.management.base import BaseCommand
from django.utils import timezone

from ingestion_engine.models.import_job import ImportJob

logger = logging.getLogger(__name__)


def _build_db_params() -> dict:
    return {
        'dbname':   config('DB_NAME',     default='TFG'),
        'user':     config('DB_USER',     default='postgres'),
        'password': config('DB_PASSWORD', default='root'),
        'host':     config('DB_HOST',     default='localhost'),
        'port':     config('DB_PORT',     default='5432'),
        'options':  f"-c search_path={config('DB_SCHEMA', default='public')},public",
    }


def perform_cleanup(days: int = 30, dry_run: bool = False) -> dict:
    """
    Elimina filas de las tablas staging para los jobs completados antes del cutoff.

    Args:
        days:    número de días hacia atrás (default 30). Jobs completados ANTES de
                 `now - days` se procesan.
        dry_run: si True, solo cuenta cuántas filas se borrarían pero no toca la BD.

    Returns:
        dict con la forma:
            {
                'jobs_processed': int,
                'rows_deleted':   int,
                'tables_skipped': int,
                'dry_run':        bool,
                'details':        [{'table': str, 'job_id': str, 'rows': int}, ...]
            }
    """
    cutoff = timezone.now() - timedelta(days=days)

    jobs = ImportJob.objects.filter(
        status='completed',
        completed_at__lte=cutoff,
        template__table_name__isnull=False,
    ).exclude(
        template__table_name='',
    ).select_related('template')

    result = {
        'jobs_processed': 0,
        'rows_deleted':   0,
        'tables_skipped': 0,
        'dry_run':        dry_run,
        'details':        [],
    }

    if not jobs.exists():
        return result

    db_params = _build_db_params()
    conn = psycopg2.connect(**db_params)
    conn.autocommit = False
    try:
        cur = conn.cursor()
        for job in jobs:
            table_name = job.template.table_name
            staging_table = f"{table_name}_staging"

            cur.execute("SELECT to_regclass(%s)", (staging_table,))
            exists = cur.fetchone()[0]
            if not exists:
                result['tables_skipped'] += 1
                continue

            cur.execute(f'SELECT COUNT(*) FROM "{staging_table}"')
            row_count = cur.fetchone()[0]

            if not dry_run:
                cur.execute(f'DELETE FROM "{staging_table}"')
                result['rows_deleted'] += cur.rowcount
            else:
                # En dry_run reportamos cuántas filas se borrarían
                result['rows_deleted'] += row_count

            result['jobs_processed'] += 1
            result['details'].append({
                'table':  staging_table,
                'job_id': str(job.id),
                'rows':   row_count,
            })

        if not dry_run:
            conn.commit()
        cur.close()
    finally:
        conn.close()

    return result


class Command(BaseCommand):
    help = 'Delete staging table rows for completed import jobs older than N days.'

    def add_arguments(self, parser):
        parser.add_argument(
            '--days', type=int, default=30,
            help='Delete staging rows for jobs completed more than this many days ago (default: 30).',
        )
        parser.add_argument(
            '--dry-run', action='store_true',
            help='Show what would be deleted without actually deleting.',
        )

    def handle(self, *args, **options):
        try:
            result = perform_cleanup(days=options['days'], dry_run=options['dry_run'])
        except psycopg2.Error as e:
            self.stderr.write(self.style.ERROR(f'Database error: {e}'))
            raise

        if result['jobs_processed'] == 0 and result['tables_skipped'] == 0:
            self.stdout.write('No completed jobs found matching criteria.')
            return

        for d in result['details']:
            prefix = '[DRY RUN] Would delete' if result['dry_run'] else 'Deleted'
            self.stdout.write(
                f"  {prefix} {d['rows']} rows from {d['table']} (job {d['job_id']})"
            )

        if result['tables_skipped']:
            self.stdout.write(
                self.style.WARNING(
                    f"  {result['tables_skipped']} staging table(s) did not exist, skipped."
                )
            )

        if result['dry_run']:
            self.stdout.write(self.style.SUCCESS('Dry run complete. No rows deleted.'))
        else:
            self.stdout.write(
                self.style.SUCCESS(f"Done. Total rows deleted: {result['rows_deleted']}")
            )

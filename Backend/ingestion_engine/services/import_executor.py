"""
ImportExecutor
--------------
Orchestrates the full pipeline for a confirmed ImportJob:

  1. Load the stored file into a DataFrame  (MappingEngine.load_dataframe)
  2. Apply the user mapping                 (MappingEngine.apply)
  3. Validate all rows                      (ValidationService.validate)
  4. Persist row-level errors               (ImportError.objects.bulk_create)
  5a. [dry_run=True]  Return validation summary -- NO staging write
  5b. [dry_run=False] Write to staging via PostgreSQL COPY
  6. Execute SQL merge stored procedure     (ejecutar_merge, if strategy=staging_merge)
  7. Update ImportJob with final status and stats

Reuses from excel_import/utils.py:
  - importar_staging_con_copy()
  - ejecutar_merge()
"""
import os
import tempfile
import time
import logging
from datetime import datetime, timezone as dt_timezone

import dns.exception
import dns.resolver
import httpx
import pandas as pd
import psycopg2
from decouple import config

from excel_import.utils import importar_staging_con_copy, ejecutar_merge
from ..domain.entities import ImportResult, RowError
from ..models.import_job import ImportJob
from ..models.import_error import ImportError as ImportErrorModel
from .mapping_engine import MappingEngine
from .validation_service import ValidationService, _EMAIL_RE
from .file_storage import FileStorageService
from .post_import_validator import PostImportValidator

logger = logging.getLogger(__name__)

class ImportExecutor:
    """Single-responsibility: run one import job end-to-end and persist results."""

    def __init__(self):
        self.mapping_engine = MappingEngine()
        self.validation_service = ValidationService()
        self.storage_service = FileStorageService()

    def execute(self, job: ImportJob, dry_run: bool = False) -> ImportResult:
        """
        Main entry point.

        Args:
            job:     ImportJob instance (status must be 'pending' or 'previewing').
            dry_run: When True, validate only -- do NOT write to staging table.
        """
        t_start = time.time()
        if not dry_run:
            job.status = 'importing'
            job.save(update_fields=['status'])

        try:
            template = job.template
            fields = list(
                template.fields
                .prefetch_related('validation_rules')
                .order_by('order')
            )
            destination_fields = [f.destination_field for f in fields]

            # 1. Resolve the stored file path
            abs_path = self.storage_service.resolve(job.stored_file_path)
            if not os.path.exists(abs_path):
                raise FileNotFoundError(
                    f"Uploaded file not found at '{abs_path}'. "
                    "It may have been cleaned up. Please re-upload."
                )

            # 2. Load full DataFrame
            sheet_name = job.extra_params.get('sheet_name')
            header_row_index = int(job.extra_params.get('header_row_index', 0))
            file_type = job.extra_params.get('file_type', 'excel')

            df_raw = self.mapping_engine.load_dataframe(
                abs_path, sheet_name, header_row_index, file_type
            )
            job.total_rows = len(df_raw)

            # 3. Apply mapping
            df_mapped, mapping_spec = self.mapping_engine.apply(
                df_raw, job.column_mapping, destination_fields
            )

            # 4. Validate
            dup_keys = (
                job.extra_params.get('duplicate_key_fields')
                or getattr(template, 'key_columns', None)
                or []
            )
            cross_rules = list(
                template.cross_column_rules
                .filter(is_active=True)
                .select_related('field_a', 'field_b')
            )
            cond_rules = list(
                template.conditional_rules
                .filter(is_active=True)
                .select_related('condition_field', 'target_field')
            )
            validation_result = self.validation_service.validate(
                df_mapped, fields,
                duplicate_key_fields=dup_keys if dup_keys else None,
                cross_column_rules=cross_rules,
                conditional_rules=cond_rules,
            )

            #     before staging write, inside the Celery worker (non-blocking).
            url_errors = self._check_url_reachability(df_mapped, fields)
            if url_errors:
                validation_result.errors.extend(url_errors)
                validation_result.error_count = len(validation_result.errors)

            #     I/O de red (DNS), keeps ValidationService puro y testable.
            email_errors = self._check_email_mx_reachability(df_mapped, fields)
            if email_errors:
                validation_result.errors.extend(email_errors)
                validation_result.error_count = len(validation_result.errors)

            # 5. Persist row-level errors (even on dry_run so user can see them)
            if validation_result.errors:
                error_objects = [
                    ImportErrorModel(
                        job=job,
                        row_number=e.row_number,
                        column_name=e.column_name,
                        raw_value=str(e.raw_value)[:2000],
                        error_code=e.error_code,
                        message=e.message,
                        severity=e.severity,
                    )
                    for e in validation_result.errors
                ]
                ImportErrorModel.objects.filter(job=job).delete()
                ImportErrorModel.objects.bulk_create(error_objects, batch_size=500)

            # 5a. DRY RUN -- stop here, no staging write
            if dry_run:
                duration = round(time.time() - t_start, 2)
                return ImportResult(
                    job_id=str(job.id),
                    status='previewing',
                    imported_rows=0,
                    error_rows=validation_result.error_count,
                    skipped_rows=0,
                    duration_seconds=duration,
                    merge_executed=False,
                    errors=validation_result.errors,
                    validation_summary=validation_result.summary,
                    message=(
                        f"Validación previa: {validation_result.valid_count} filas válidas, "
                        f"{validation_result.error_count} filas con errores."
                    ),
                )

            # 5b. ABORT if fatal validation errors
            if validation_result.has_fatal_errors:
                job.status = 'failed'
                job.status_message = 'Errores fatales de validación. No se importaron datos.'
                job.error_rows = validation_result.error_count
                job.imported_rows = 0
                job.duration_seconds = round(time.time() - t_start, 2)
                job.completed_at = datetime.now(dt_timezone.utc)
                job.save()
                return ImportResult(
                    job_id=str(job.id), status='failed',
                    imported_rows=0, error_rows=validation_result.error_count,
                    skipped_rows=0,
                    duration_seconds=job.duration_seconds,
                    merge_executed=False, errors=validation_result.errors,
                    validation_summary=validation_result.summary,
                    message=job.status_message,
                )

            # 6. Write valid rows to staging via PostgreSQL COPY
            rows_to_import = validation_result.valid_rows
            df_valid = pd.DataFrame(rows_to_import)

            now_str = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
            df_valid['fin'] = now_str
            df_valid['fout'] = '9999-12-31 23:59:59'

            tmp = tempfile.NamedTemporaryFile(
                mode='w', delete=False, suffix='.csv',
                encoding='utf-8', newline='',
            )
            df_valid.to_csv(tmp.name, index=False)
            tmp.close()

            try:
                db_params = self._build_db_params()
                # Dynamic schema: staging table is <table_name>_staging
                # Legacy schema:  staging table is template.target_table
                if template.table_name:
                    staging_table = f"{template.table_name}_staging"
                else:
                    staging_table = template.target_table
                importar_staging_con_copy(tmp.name, staging_table, db_params)
                imported = len(rows_to_import)
            finally:
                os.unlink(tmp.name)

            # 7. Execute SQL merge stored procedure
            merge_ok = False
            merge_error_msg = None
            if template.table_name:
                success, err = ejecutar_merge(template.table_name)
                merge_ok = success
                merge_error_msg = err
                if not success:
                    logger.error(f"Merge failed for job {job.id}: {err}")

            if merge_ok and template.table_name:
                self._cleanup_staging(template.table_name)

            # 8. Post-import validation (if template has active post rules)
            post_validation_result = None
            if merge_ok and template.table_name:
                has_post_rules = template.fields.filter(
                    validation_rules__phase='post',
                    validation_rules__is_active=True,
                ).exists()
                if has_post_rules:
                    try:
                        post_validator = PostImportValidator()
                        post_validation_result = post_validator.validate(
                            template, self._build_db_params()
                        )
                        logger.info(
                            f"Post-validation for job {job.id}: "
                            f"{len(post_validation_result.violations)} violations."
                        )
                    except Exception as pv_exc:
                        logger.error(f"Post-validation error for job {job.id}: {pv_exc}")

            # 9. Finalise job
            duration = round(time.time() - t_start, 2)
            skipped = (job.total_rows or 0) - imported - validation_result.error_count
            job.status = 'completed'
            merge_detail = f" Error: {merge_error_msg[:200]}" if merge_error_msg else ""
            post_detail = (
                f" Validación post: {len(post_validation_result.violations)} violaciones."
                if post_validation_result and post_validation_result.has_violations
                else ""
            )
            job.status_message = (
                f"Importadas {imported} filas en {duration}s. "
                f"Errores: {validation_result.error_count}. "
                f"Merge: {'sí' if merge_ok else 'no'}.{merge_detail}{post_detail}"
            )
            job.imported_rows = imported
            job.error_rows = validation_result.error_count
            job.skipped_rows = max(skipped, 0)
            job.duration_seconds = duration
            job.completed_at = datetime.now(dt_timezone.utc)
            job.save()

            return ImportResult(
                job_id=str(job.id),
                status='completed',
                imported_rows=imported,
                error_rows=validation_result.error_count,
                skipped_rows=max(skipped, 0),
                duration_seconds=duration,
                merge_executed=merge_ok,
                errors=validation_result.errors,
                validation_summary=validation_result.summary,
                post_validation=post_validation_result,
                message=job.status_message,
            )

        except Exception as exc:
            logger.exception(f"Job {job.id} failed: {exc}")
            job.status = 'failed'
            job.status_message = str(exc)
            job.duration_seconds = round(time.time() - t_start, 2)
            job.completed_at = datetime.now(dt_timezone.utc)
            job.save()
            raise

    @staticmethod
    def _cleanup_staging(table_name: str) -> None:
        """ """
        staging_table = f"{table_name}_staging"
        try:
            db_params = ImportExecutor._build_db_params()
            with psycopg2.connect(**db_params) as conn:
                with conn.cursor() as cur:
                    cur.execute(f'DELETE FROM "{staging_table}"')
            logger.info(f"Cleaned up staging table {staging_table}")
        except Exception as exc:
            logger.warning(f"Staging cleanup failed for {staging_table}: {exc}")

    @staticmethod
    def _check_url_reachability(df_mapped, fields) -> list:
        """
        Runs synchronously inside the Celery worker (not in the HTTP request thread),
        using httpx with a connection pool for parallel checks.

        Returns a list of RowError objects (empty if no url_reachable rules active).
"""
        url_fields = []
        for f in fields:
            for rule in f.validation_rules.all():
                if rule.rule_type == 'url_reachable' and rule.is_active:
                    url_fields.append((f, rule))
                    break

        if not url_fields:
            return []

        errors = []
        limits = httpx.Limits(max_connections=20, max_keepalive_connections=10)

        with httpx.Client(limits=limits, follow_redirects=True) as client:
            for field_obj, rule in url_fields:
                col = field_obj.destination_field
                if col not in df_mapped.columns:
                    continue

                timeout = float((rule.params or {}).get('timeout', 5))
                severity = rule.severity or 'error'
                custom_msg = rule.custom_message or ''

                for row_idx, raw_val in enumerate(df_mapped[col], start=2):
                    if not raw_val or not isinstance(raw_val, str):
                        continue
                    url = raw_val.strip()
                    if not url:
                        continue
                    try:
                        resp = client.head(url, timeout=timeout)
                        if resp.status_code >= 400:
                            raise httpx.HTTPStatusError(
                                f"HTTP {resp.status_code}", request=None, response=resp
                            )
                    except Exception as exc:
                        errors.append(RowError(
                            row_number=row_idx,
                            column_name=col,
                            raw_value=url,
                            error_code='URL_UNREACHABLE',
                            message=custom_msg or f"URL no alcanzable: {exc}",
                            severity=severity,
                        ))

        return errors

    @staticmethod
    def _check_email_mx_reachability(df_mapped, fields) -> list:
        """
        'email_reachable' activa:

          1. Sintaxis: si el valor no cumple el regex de email → EMAIL_FORMAT_FAIL.
          2. DNS MX:  si el dominio no tiene registro MX → EMAIL_MX_UNREACHABLE.

        Si el paso 1 falla, NO se ejecuta el paso 2 (un email mal escrito no se
        considera "MX inalcanzable", se considera mal formado).

        El dominio se cachea por ejecución para no resolver N veces el mismo
        proveedor cuando el fichero trae muchos emails iguales.

        Returns una lista de RowError (vacía si no hay reglas email_reachable activas).
"""
        email_fields = []
        for f in fields:
            for rule in f.validation_rules.all():
                if rule.rule_type == 'email_reachable' and rule.is_active:
                    email_fields.append((f, rule))
                    break

        if not email_fields:
            return []

        errors = []
        resolver = dns.resolver.Resolver()
        domain_cache: dict = {}  # domain -> (ok: bool, error_msg: str | None)

        def _resolve_domain(domain: str, timeout: float):
            if domain in domain_cache:
                return domain_cache[domain]
            resolver.timeout = timeout
            resolver.lifetime = timeout
            try:
                answers = resolver.resolve(domain, 'MX')
                if len(answers) == 0:
                    result = (False, 'sin registros MX')
                else:
                    result = (True, None)
            except dns.resolver.NXDOMAIN:
                result = (False, 'dominio inexistente (NXDOMAIN)')
            except dns.resolver.NoAnswer:
                result = (False, 'sin registros MX')
            except dns.resolver.NoNameservers:
                result = (False, 'sin servidores DNS que respondan')
            except dns.exception.Timeout:
                result = (False, 'timeout DNS')
            except Exception as exc:
                result = (False, f'error DNS: {exc}')
            domain_cache[domain] = result
            return result

        for field_obj, rule in email_fields:
            col = field_obj.destination_field
            if col not in df_mapped.columns:
                continue

            timeout = float((rule.params or {}).get('timeout', 5))
            severity = rule.severity or 'error'
            custom_msg = rule.custom_message or ''

            for row_idx, raw_val in enumerate(df_mapped[col], start=2):
                if not raw_val or not isinstance(raw_val, str):
                    continue
                email = raw_val.strip()
                if not email:
                    continue

                # PASO 1 — Sintaxis (mismo regex que la regla email_format)
                if not _EMAIL_RE.match(email):
                    errors.append(RowError(
                        row_number=row_idx,
                        column_name=col,
                        raw_value=email,
                        error_code='EMAIL_FORMAT_FAIL',
                        message=custom_msg or f"Formato de email inválido: {email}",
                        severity=severity,
                    ))
                    continue  # no probamos MX si la sintaxis está mal

                # PASO 2 — DNS MX
                domain = email.rsplit('@', 1)[1].strip().lower()
                if not domain:
                    continue
                ok, err_msg = _resolve_domain(domain, timeout)
                if not ok:
                    errors.append(RowError(
                        row_number=row_idx,
                        column_name=col,
                        raw_value=email,
                        error_code='EMAIL_MX_UNREACHABLE',
                        message=custom_msg or f"Dominio del email no alcanzable: {err_msg}",
                        severity=severity,
                    ))

        return errors

    @staticmethod
    def _build_db_params() -> dict:
        db_schema = config('DB_SCHEMA', default='public')
        return {
            'dbname':   config('DB_NAME',     default='TFG'),
            'user':     config('DB_USER',     default='postgres'),
            'password': config('DB_PASSWORD', default='root'),
            'host':     config('DB_HOST',     default='localhost'),
            'port':     config('DB_PORT',     default='5432'),
            'options':  f'-c search_path={db_schema},public',
        }

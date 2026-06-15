"""
PostImportValidator
───────────────────
Executes post-import validation rules against the ACTIVE table
(not staging) after the merge stored procedure has completed.

Supported rule types (phase='post'):
  unique_table   — detects duplicate values in a column of the active table.
  ref_integrity  — detects values that do not exist in a referenced table/column.

Returns a PostValidationResult entity (read-only DB queries, no writes).
"""
import logging
import psycopg2

from ..domain.entities import PostViolation, PostValidationResult
from ..models import DatasetTemplate

logger = logging.getLogger(__name__)

# Maximum number of sample values included per violation
_MAX_SAMPLES = 5


class PostImportValidator:
    """
    Runs post-import constraint rules via raw SQL on the active table.
    The active table name is derived from template.table_name (the dynamic schema name).
    """

    def validate(self, template: DatasetTemplate, db_params: dict) -> PostValidationResult:
        """
        Args:
            template:  DatasetTemplate instance with fields and their validation_rules prefetched.
            db_params: dict with psycopg2 connection params (dbname, user, password, host, port).

        Returns:
            PostValidationResult with a list of PostViolation entries.
        """
        active_table = template.table_name
        if not active_table:
            # Legacy templates without a table_name cannot use post-validation
            return PostValidationResult(violations=[], has_violations=False)

        # Collect all active post-import rules across all fields
        post_rules = []
        for field in template.fields.prefetch_related('validation_rules').all():
            for rule in field.validation_rules.all():
                if rule.is_active and rule.phase == 'post':
                    post_rules.append((field.destination_field, rule))

        if not post_rules:
            return PostValidationResult(violations=[], has_violations=False)

        violations = []
        try:
            conn = psycopg2.connect(**{k: v for k, v in db_params.items() if k != 'options'})
            schema = (db_params.get('options', '') or '').replace('-c search_path=', '').split(',')[0].strip() or 'public'
            with conn:
                with conn.cursor() as cur:
                    for dest_field, rule in post_rules:
                        violation = None
                        if rule.rule_type == 'unique_table':
                            violation = _check_unique_table(
                                cur, active_table, schema, dest_field, rule
                            )
                        elif rule.rule_type == 'ref_integrity':
                            violation = _check_ref_integrity(
                                cur, active_table, schema, dest_field, rule
                            )
                        if violation:
                            violations.append(violation)
            conn.close()
        except Exception as exc:
            logger.error(f"PostImportValidator error for table '{active_table}': {exc}")
            # Return partial results rather than raising — violations found so far are still valid
        return PostValidationResult(
            violations=violations,
            has_violations=bool(violations),
        )


# ── Rule implementations ──────────────────────────────────────────────────────

def _check_unique_table(cur, table: str, schema: str, column: str, rule) -> PostViolation | None:
    """
    Finds values in `column` that appear more than once in the active table.
    SQL: SELECT column, COUNT(*) FROM table GROUP BY column HAVING COUNT(*) > 1
    """
    qualified = f'"{schema}"."{table}"'
    try:
        cur.execute(
            f'SELECT "{column}", COUNT(*) AS cnt '
            f'FROM {qualified} '
            f'GROUP BY "{column}" '
            f'HAVING COUNT(*) > 1 '
            f'ORDER BY cnt DESC '
            f'LIMIT %s',
            (_MAX_SAMPLES,),
        )
        rows = cur.fetchall()
    except Exception as exc:
        logger.warning(f"unique_table check failed for {table}.{column}: {exc}")
        return None

    if not rows:
        return None

    affected_count = sum(r[1] for r in rows)
    sample_values = [str(r[0]) for r in rows[:_MAX_SAMPLES]]

    return PostViolation(
        field=column,
        rule_type='unique_table',
        affected_count=affected_count,
        sample_values=sample_values,
    )


def _check_ref_integrity(cur, table: str, schema: str, column: str, rule) -> PostViolation | None:
    """
    Finds values in `column` that do not exist in the referenced table/column.
    SQL: SELECT a.column FROM table a
         LEFT JOIN ref_table r ON a.column = r.ref_column
         WHERE r.ref_column IS NULL AND a.column IS NOT NULL
    """
    params = rule.params or {}
    ref_table = params.get('ref_table')
    ref_column = params.get('ref_column')

    if not ref_table or not ref_column:
        logger.warning(
            f"ref_integrity rule pk={rule.pk} missing ref_table/ref_column params."
        )
        return None

    qualified = f'"{schema}"."{table}"'
    ref_qualified = f'"{schema}"."{ref_table}"'

    try:
        cur.execute(
            f'SELECT DISTINCT a."{column}" '
            f'FROM {qualified} a '
            f'LEFT JOIN {ref_qualified} r ON a."{column}" = r."{ref_column}" '
            f'WHERE r."{ref_column}" IS NULL '
            f'  AND a."{column}" IS NOT NULL '
            f'LIMIT %s',
            (_MAX_SAMPLES,),
        )
        rows = cur.fetchall()
    except Exception as exc:
        logger.warning(f"ref_integrity check failed for {table}.{column} → {ref_table}.{ref_column}: {exc}")
        return None

    if not rows:
        return None

    sample_values = [str(r[0]) for r in rows]

    # Get total affected count
    try:
        cur.execute(
            f'SELECT COUNT(*) '
            f'FROM {qualified} a '
            f'LEFT JOIN {ref_qualified} r ON a."{column}" = r."{ref_column}" '
            f'WHERE r."{ref_column}" IS NULL '
            f'  AND a."{column}" IS NOT NULL',
        )
        total = cur.fetchone()[0]
    except Exception:
        total = len(rows)

    return PostViolation(
        field=column,
        rule_type='ref_integrity',
        affected_count=total,
        sample_values=sample_values,
    )

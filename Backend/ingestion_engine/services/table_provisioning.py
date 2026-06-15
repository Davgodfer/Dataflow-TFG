"""
TableProvisioningService
========================
Given a DatasetTemplate with table_name + TemplateField records, creates:
  - <table_name>_staging   (fast bulk-load target, no UNIQUE on key cols)
  - <table_name>           (active table, UNIQUE constraint on key cols)
  - <table_name>_historico (archive of changed rows, no UNIQUE)
  - PostgreSQL stored procedure: merge_<table_name>()

  1. INSERT changed rows into _historico (fout = NOW())
  2. UPDATE changed rows in active table
  3. INSERT new rows (not yet in active) from staging
  4. TRUNCATE staging
"""
import re
from django.db import connection

# Maps TemplateField.field_type → PostgreSQL column type.
# Note: 'integer' is BIGINT (8-byte) rather than INTEGER (4-byte) so we cover
# real-world identifiers like phone numbers, external system IDs, and large
# counters that exceed the 2^31-1 range of INTEGER.
FIELD_TYPE_SQL = {
    'string':    'VARCHAR(500)',
    'integer':   'BIGINT',
    'decimal':   'NUMERIC(20, 6)',
    'date':      'DATE',
    'datetime':  'TIMESTAMP',
    'boolean':   'BOOLEAN',
    'time':      'TIME',
    'latitude':  'DOUBLE PRECISION',
    'longitude': 'DOUBLE PRECISION',
}

_VALID_TABLE_NAME_RE = re.compile(r'^[a-z][a-z0-9_]{0,62}$')

def _validate_table_name(table_name: str):
    if not _VALID_TABLE_NAME_RE.match(table_name):
        raise ValueError(
            f"Invalid table_name '{table_name}'. "
            "Must start with a letter, contain only lowercase letters, digits, underscores, "
            "and be at most 63 characters long."
        )

class TableProvisioningService:
    """
    Creates the 3-table set and merge stored procedure for a user-defined schema.
    All DDL is idempotent (CREATE TABLE IF NOT EXISTS, CREATE OR REPLACE PROCEDURE).
    """

    def provision(self, template) -> dict:
        """
        Provision all 3 tables and the merge procedure.

        Args:
            template: DatasetTemplate instance with table_name and related fields

        Returns:
            dict with keys: tables_created (bool), procedure_created (bool)
        """
        _validate_table_name(template.table_name)

        fields = list(template.fields.order_by('order'))
        key_field_names = template.key_columns or []

        if not fields:
            raise ValueError("Template must have at least one field before provisioning.")
        if not key_field_names:
            raise ValueError("Template must have at least one key column defined.")

        col_defs = self._col_defs(fields)
        key_fields = [f for f in fields if f.destination_field in key_field_names]

        with connection.cursor() as cur:
            self._create_staging_table(cur, template.table_name, col_defs)
            self._create_active_table(cur, template.table_name, col_defs, key_fields)
            self._create_historico_table(cur, template.table_name, col_defs)
            self._create_merge_procedure(cur, template.table_name, fields, key_fields)

        return {'tables_created': True, 'procedure_created': True}

    def _col_defs(self, fields) -> str:
        """Build the SQL column definition list (without id/fin/fout)."""
        parts = []
        for f in fields:
            sql_type = FIELD_TYPE_SQL.get(f.field_type, 'TEXT')
            nullable = '' if f.is_required else ''
            parts.append(f'    "{f.destination_field}" {sql_type}{nullable}')
        return ',\n'.join(parts)

    def _create_staging_table(self, cur, table_name: str, col_defs: str):
        """Staging table: no UNIQUE constraint — allows re-import without conflicts."""
        cur.execute(f'''
            CREATE TABLE IF NOT EXISTS "{table_name}_staging" (
                id SERIAL PRIMARY KEY,
{col_defs},
                fin  TIMESTAMP NOT NULL DEFAULT NOW(),
                fout TIMESTAMP NOT NULL DEFAULT '9999-12-31 23:59:59'
            );
        ''')

    def _create_active_table(self, cur, table_name: str, col_defs: str, key_fields):
        """Active table: UNIQUE constraint on key columns ensures one live version per key."""
        key_col_list = ', '.join(f'"{f.destination_field}"' for f in key_fields)
        cur.execute(f'''
            CREATE TABLE IF NOT EXISTS "{table_name}" (
                id SERIAL PRIMARY KEY,
{col_defs},
                fin  TIMESTAMP NOT NULL DEFAULT NOW(),
                fout TIMESTAMP NOT NULL DEFAULT '9999-12-31 23:59:59',
                UNIQUE ({key_col_list})
            );
        ''')

    def _create_historico_table(self, cur, table_name: str, col_defs: str):
        """Historical table: no UNIQUE — accumulates all past versions."""
        cur.execute(f'''
            CREATE TABLE IF NOT EXISTS "{table_name}_historico" (
                id SERIAL PRIMARY KEY,
{col_defs},
                fin  TIMESTAMP NOT NULL DEFAULT NOW(),
                fout TIMESTAMP NOT NULL DEFAULT NOW()
            );
        ''')

    def _create_merge_procedure(self, cur, table_name: str, fields, key_fields):
        """
        Generate and install a PostgreSQL stored procedure:
            CALL merge_<table_name>();

            1. Archive rows that changed (insert into _historico)
            2. Update changed rows in active table
            3. Insert new rows (not yet in active)
            4. Truncate staging
"""
        data_fields = [f for f in fields]  # all user-defined fields (excludes id/fin/fout)

        # --- JOIN condition on key columns (aliases s=active, stg=staging/subquery) ---
        key_join = ' AND '.join(
            f's."{f.destination_field}" = stg."{f.destination_field}"'
            for f in key_fields
        )

        # --- Change detection (any data column differs) ---
        change_detect = ' OR\n        '.join(
            f's."{f.destination_field}" IS DISTINCT FROM stg."{f.destination_field}"'
            for f in data_fields
        )

        # --- Column lists ---
        col_names    = ', '.join(f'"{f.destination_field}"' for f in data_fields)
        stg_col_refs = ', '.join(f'stg."{f.destination_field}"' for f in data_fields)
        # Active-table refs: archive OLD active values (not new staging values)
        s_col_refs   = ', '.join(f's."{f.destination_field}"' for f in data_fields)

        # Key column lists for DISTINCT ON / ORDER BY / ON CONFLICT
        key_col_list  = ', '.join(f'"{f.destination_field}"' for f in key_fields)   # no alias
        key_stg_order = ', '.join(f'stg."{f.destination_field}"' for f in key_fields)  # stg alias

        # --- UPDATE SET clause (non-key data columns only) ---
        non_key_data_fields = [
            f for f in data_fields
            if f.destination_field not in {k.destination_field for k in key_fields}
        ]
        if non_key_data_fields:
            update_set = ',\n            '.join(
                f'"{f.destination_field}" = stg."{f.destination_field}"'
                for f in non_key_data_fields
            )
            update_set += ',\n            fin = NOW(),\n            fout = \'9999-12-31 23:59:59\''
        else:
            update_set = 'fin = NOW(), fout = \'9999-12-31 23:59:59\''

        # --- Deduplication subquery: one row per key (eliminates duplicate keys in staging) ---
        dedup_subquery = (
            f'(\n        SELECT DISTINCT ON ({key_col_list}) {col_names}\n'
            f'        FROM "{table_name}_staging"\n'
            f'        ORDER BY {key_col_list}\n'
            f'    )'
        )

        procedure_sql = f'''
CREATE OR REPLACE PROCEDURE merge_{table_name}()
LANGUAGE plpgsql
AS $$
BEGIN
    -- STEP 1: Archive changed rows into _historico (OLD active values)
    -- Uses dedup subquery so duplicate staging keys don't create multiple archive rows
    INSERT INTO "{table_name}_historico" ({col_names}, fin, fout)
    SELECT {s_col_refs},
           s.fin,
           NOW()
    FROM "{table_name}" s
    JOIN {dedup_subquery} stg ON {key_join}
    WHERE {change_detect};

    -- STEP 2: Update changed rows in active table
    -- Uses dedup subquery so each active row is updated exactly once
    UPDATE "{table_name}" s
    SET {update_set}
    FROM {dedup_subquery} stg
    WHERE {key_join}
      AND ({change_detect});

    -- STEP 3: Insert new rows from staging
    -- DISTINCT ON deduplicates staging by key (picks first row per key)
    -- ON CONFLICT DO NOTHING gracefully skips keys already in the active table
    INSERT INTO "{table_name}" ({col_names}, fin, fout)
    SELECT DISTINCT ON ({key_stg_order}) {stg_col_refs},
           NOW(),
           '9999-12-31 23:59:59'
    FROM "{table_name}_staging" stg
    ORDER BY {key_stg_order}
    ON CONFLICT ({key_col_list}) DO NOTHING;

    -- STEP 4: Clear staging
    DELETE FROM "{table_name}_staging";
END;
$$;
'''
        cur.execute(procedure_sql)

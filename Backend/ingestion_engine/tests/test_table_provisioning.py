"""
Unit tests for TableProvisioningService — type-mapping contract.

The service emits PostgreSQL DDL based on the FIELD_TYPE_SQL dict. These
tests do not exercise actual DDL execution (that needs a live Postgres);
they pin down the type-mapping contract and the column-definition output,
which is where most regressions land.

Regression-tracked:
         causing COPY failures for phone numbers and large external IDs.
         (time, latitude, longitude) that were missing entirely.
"""
import pytest

from ingestion_engine.models.template_field import TemplateField
from ingestion_engine.services.table_provisioning import (
    FIELD_TYPE_SQL,
    TableProvisioningService,
    _validate_table_name,
)

# ── Type mapping coverage ─────────────────────────────────────────────────────

class TestFieldTypeSqlMapping:
    """The dict must cover every field_type defined in the model."""

    def test_every_model_field_type_has_sql_mapping(self):
        model_types = {choice[0] for choice in TemplateField.FIELD_TYPES}
        mapped_types = set(FIELD_TYPE_SQL.keys())
        missing = model_types - mapped_types
        assert not missing, (
            f"FIELD_TYPE_SQL is missing entries for: {missing}. "
            "Adding a field_type to TemplateField.FIELD_TYPES requires a matching "
            "SQL type in FIELD_TYPE_SQL or new schemas will fall back to TEXT."
        )

    @pytest.mark.parametrize('field_type,expected_sql', [
        ('string',    'VARCHAR(500)'),
        ('integer',   'BIGINT'),
        ('decimal',   'NUMERIC(20, 6)'),
        ('date',      'DATE'),
        ('datetime',  'TIMESTAMP'),
        ('boolean',   'BOOLEAN'),
        ('time',      'TIME'),
        ('latitude',  'DOUBLE PRECISION'),
        ('longitude', 'DOUBLE PRECISION'),
    ])
    def test_sql_type_per_field_type(self, field_type, expected_sql):
        assert FIELD_TYPE_SQL[field_type] == expected_sql

    def test_integer_uses_bigint_not_integer(self):
        """
        exceeds INTEGER (max 2147483647) but fits comfortably in BIGINT
        (max ~9.2 × 10^18).
"""
        assert FIELD_TYPE_SQL['integer'] == 'BIGINT'
        assert FIELD_TYPE_SQL['integer'] != 'INTEGER'

# ── Column-definition rendering ───────────────────────────────────────────────

class TestColDefs:
    def test_col_defs_uses_mapped_types(self, make_field):
        svc = TableProvisioningService()
        fields = [
            make_field('id_value', field_type='integer'),
            make_field('precio',   field_type='decimal'),
            make_field('lat',      field_type='latitude'),
            make_field('lon',      field_type='longitude'),
            make_field('hora',     field_type='time'),
        ]
        sql = svc._col_defs(fields)
        # Each column appears with its expected SQL type
        assert '"id_value" BIGINT' in sql
        assert '"precio" NUMERIC(20, 6)' in sql
        assert '"lat" DOUBLE PRECISION' in sql
        assert '"lon" DOUBLE PRECISION' in sql
        assert '"hora" TIME' in sql

    def test_col_defs_unknown_type_falls_back_to_text(self, make_field):
        """Defensive: if a field_type slips through validation, the column is
        provisioned as TEXT (safe fallback) rather than raising."""
        svc = TableProvisioningService()
        sql = svc._col_defs([make_field('rare', field_type='unknown_type')])
        assert '"rare" TEXT' in sql

# ── Table-name validation ─────────────────────────────────────────────────────

class TestTableNameValidator:
    @pytest.mark.parametrize('valid', [
        'a',
        'mi_tabla',
        'puntos_2026',
        'a_b_c_d_e',
    ])
    def test_valid_table_names(self, valid):
        _validate_table_name(valid)  # should not raise

    @pytest.mark.parametrize('invalid', [
        '1starts_with_digit',
        'has-hyphen',
        'has space',
        '_underscore_first',
        'UPPERCASE',                    # validator is strict; view normalises with .lower() before calling it
        'a' * 64,                       # too long (max 63)
        '',
    ])
    def test_invalid_table_names_raise(self, invalid):
        with pytest.raises(ValueError):
            _validate_table_name(invalid)

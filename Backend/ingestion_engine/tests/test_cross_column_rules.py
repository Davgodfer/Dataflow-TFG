"""
Two layers covered here:
  1. Unit:        the _check_cross_column primitive (operators, type-mismatch).
  2. Integration: ValidationService.validate(cross_column_rules=…) end-to-end
                  with the fake field/rule helpers.

Endpoint tests live in test_cross_column_endpoint.py (DB-backed).
"""
from datetime import datetime

import pytest

from ingestion_engine.services.validation_service import (
    ValidationService,
    _check_cross_column,
)

# ── Unit: operator semantics ─────────────────────────────────────────────────

class TestCheckCrossColumnOperators:
    @pytest.mark.parametrize('op,a,b,expected', [
        ('lt',  1, 2, True), ('lt',  2, 1, False), ('lt',  1, 1, False),
        ('lte', 1, 2, True), ('lte', 1, 1, True),  ('lte', 2, 1, False),
        ('gt',  2, 1, True), ('gt',  1, 2, False),
        ('gte', 1, 1, True), ('gte', 0, 1, False),
        ('eq',  1, 1, True), ('eq',  1, 2, False),
        ('neq', 1, 2, True), ('neq', 1, 1, False),
    ])
    def test_numeric_comparison(self, op, a, b, expected):
        assert _check_cross_column(a, op, b) is expected

    def test_dates_are_comparable(self):
        a = datetime(2026, 5, 1)
        b = datetime(2026, 6, 1)
        assert _check_cross_column(a, 'lt',  b) is True
        assert _check_cross_column(a, 'lte', a) is True
        assert _check_cross_column(b, 'gt',  a) is True

    def test_strings_compare_lexicographically(self):
        # eq / neq are universally meaningful
        assert _check_cross_column('abc', 'eq',  'abc') is True
        assert _check_cross_column('abc', 'neq', 'xyz') is True

    def test_unknown_operator_returns_true(self):
        # Unknown op → silently no-op (rule is ignored)
        assert _check_cross_column(1, 'wat', 2) is True

    def test_type_mismatch_returns_true(self):
        # Cross-type < / > raises TypeError → rule must be ignored, not crash
        assert _check_cross_column('abc', 'lt', 5) is True
        assert _check_cross_column(5, 'gt', datetime(2026, 1, 1)) is True

# ── Integration: ValidationService.validate(cross_column_rules=…) ───────────

@pytest.fixture
def svc() -> ValidationService:
    return ValidationService()

class TestCrossColumnIntegration:
    def test_date_order_violation_is_flagged(self, svc, make_field, make_cross_rule, make_df):
        f_ini = make_field('fecha_inicio', field_type='date')
        f_fin = make_field('fecha_fin',    field_type='date')
        cc = make_cross_rule(f_ini, 'lte', f_fin)
        df = make_df([
            {'fecha_inicio': '2026-05-01', 'fecha_fin': '2026-06-01'},   # OK
            {'fecha_inicio': '2026-06-01', 'fecha_fin': '2026-05-01'},   # FAIL
        ])
        result = svc.validate(df, [f_ini, f_fin], cross_column_rules=[cc])
        codes = [e.error_code for e in result.errors]
        assert codes.count('CROSS_COLUMN_FAIL') == 1
        assert result.valid_count == 1

    def test_numeric_min_lt_max_violation(self, svc, make_field, make_cross_rule, make_df):
        f_min = make_field('salario_min', field_type='decimal')
        f_max = make_field('salario_max', field_type='decimal')
        cc = make_cross_rule(f_min, 'lt', f_max)
        df = make_df([
            {'salario_min': '1000', 'salario_max': '2000'},
            {'salario_min': '3000', 'salario_max': '2500'},   # FAIL
        ])
        result = svc.validate(df, [f_min, f_max], cross_column_rules=[cc])
        assert any(e.error_code == 'CROSS_COLUMN_FAIL' for e in result.errors)

    def test_inactive_rule_is_ignored(self, svc, make_field, make_cross_rule, make_df):
        f_a = make_field('a', field_type='integer')
        f_b = make_field('b', field_type='integer')
        cc = make_cross_rule(f_a, 'lt', f_b, is_active=False)
        df = make_df([{'a': '5', 'b': '1'}])   # would fail if rule were active
        result = svc.validate(df, [f_a, f_b], cross_column_rules=[cc])
        assert not any(e.error_code == 'CROSS_COLUMN_FAIL' for e in result.errors)

    def test_empty_field_skips_rule(self, svc, make_field, make_cross_rule, make_df):
        f_a = make_field('a', field_type='integer')
        f_b = make_field('b', field_type='integer')
        cc = make_cross_rule(f_a, 'lt', f_b)
        df = make_df([{'a': '5', 'b': ''}])    # b empty → rule not evaluated
        result = svc.validate(df, [f_a, f_b], cross_column_rules=[cc])
        assert not any(e.error_code == 'CROSS_COLUMN_FAIL' for e in result.errors)

    def test_severity_propagates_to_error(self, svc, make_field, make_cross_rule, make_df):
        f_a = make_field('a', field_type='integer')
        f_b = make_field('b', field_type='integer')
        cc = make_cross_rule(f_a, 'lt', f_b, severity='warning')
        df = make_df([{'a': '5', 'b': '1'}])
        result = svc.validate(df, [f_a, f_b], cross_column_rules=[cc])
        cross_errs = [e for e in result.errors if e.error_code == 'CROSS_COLUMN_FAIL']
        assert cross_errs and all(e.severity == 'warning' for e in cross_errs)
        # Warning severity does not block the row from being valid
        assert result.valid_count == 1

    def test_custom_message_overrides_default(self, svc, make_field, make_cross_rule, make_df):
        f_a = make_field('inicio', field_type='date')
        f_b = make_field('fin',    field_type='date')
        cc = make_cross_rule(f_a, 'lte', f_b, custom_message="La fecha de inicio no puede ser posterior al fin.")
        df = make_df([{'inicio': '2026-12-01', 'fin': '2026-01-01'}])
        result = svc.validate(df, [f_a, f_b], cross_column_rules=[cc])
        cross = next(e for e in result.errors if e.error_code == 'CROSS_COLUMN_FAIL')
        assert cross.message == "La fecha de inicio no puede ser posterior al fin."

    def test_no_cross_rules_param_means_no_evaluation(self, svc, make_field, make_df):
        f_a = make_field('a', field_type='integer')
        f_b = make_field('b', field_type='integer')
        df = make_df([{'a': '5', 'b': '1'}])
        # Don't pass cross_column_rules — must work as before (backward compatible)
        result = svc.validate(df, [f_a, f_b])
        assert result.error_count == 0

    def test_type_mismatch_silently_ignored(self, svc, make_field, make_cross_rule, make_df):
        # A cross-rule between a string and an integer field cannot be ordered.
        # The validator must NOT block the row — it should silently skip the rule.
        f_str = make_field('codigo', field_type='string')
        f_int = make_field('cantidad', field_type='integer')
        cc = make_cross_rule(f_str, 'lt', f_int)
        df = make_df([{'codigo': 'abc', 'cantidad': '5'}])
        result = svc.validate(df, [f_str, f_int], cross_column_rules=[cc])
        assert not any(e.error_code == 'CROSS_COLUMN_FAIL' for e in result.errors)

    def test_column_name_includes_operator_symbol(self, svc, make_field, make_cross_rule, make_df):
        # The error's column_name should help users locate the offending pair.
        f_a = make_field('precio_min', field_type='decimal')
        f_b = make_field('precio_max', field_type='decimal')
        cc = make_cross_rule(f_a, 'lte', f_b)
        df = make_df([{'precio_min': '50', 'precio_max': '10'}])
        result = svc.validate(df, [f_a, f_b], cross_column_rules=[cc])
        err = next(e for e in result.errors if e.error_code == 'CROSS_COLUMN_FAIL')
        assert 'precio_min' in err.column_name
        assert 'precio_max' in err.column_name
        assert '≤' in err.column_name

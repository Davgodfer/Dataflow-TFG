"""
Layers covered:
  1. Unit on the helper primitives:
     - _coerce_condition_value
     - _evaluate_condition
     - _check_assertion
  2. Integration: ValidationService.validate(conditional_rules=…) end-to-end
     using fake field/rule helpers.

Endpoint tests live in test_conditional_endpoint.py (DB-backed).
"""
from datetime import datetime, time as dt_time

import pytest

from ingestion_engine.services.validation_service import (
    ValidationService,
    _coerce_condition_value,
    _evaluate_condition,
    _check_assertion,
)

# ── _coerce_condition_value ───────────────────────────────────────────────────

class TestCoerceConditionValue:
    @pytest.mark.parametrize('raw,field_type,expected', [
        ('5',           'integer', 5),
        ('3.14',        'decimal', 3.14),
        ('  abc  ',     'string',  'abc'),
        ('true',        'boolean', True),
        ('false',       'boolean', False),
    ])
    def test_simple_types(self, raw, field_type, expected):
        assert _coerce_condition_value(raw, field_type) == expected

    def test_date_returns_datetime(self):
        result = _coerce_condition_value('2026-05-01', 'date')
        assert result == datetime(2026, 5, 1)

    def test_time_returns_dt_time(self):
        assert _coerce_condition_value('10:30', 'time') == dt_time(10, 30)

    @pytest.mark.parametrize('bad', ['abc', '', None])
    def test_malformed_returns_none(self, bad):
        assert _coerce_condition_value(bad, 'integer') is None

    def test_unknown_field_type_returns_raw(self):
        assert _coerce_condition_value('whatever', 'mystery') == 'whatever'

# ── _evaluate_condition ───────────────────────────────────────────────────────

class TestEvaluateCondition:
    def test_is_empty_true_when_value_none(self):
        assert _evaluate_condition(None, 'is_empty', '', 'string') is True

    def test_is_empty_false_when_value_present(self):
        assert _evaluate_condition('x', 'is_empty', '', 'string') is False

    def test_is_not_empty_inverse(self):
        assert _evaluate_condition('x',  'is_not_empty', '', 'string') is True
        assert _evaluate_condition(None, 'is_not_empty', '', 'string') is False

    @pytest.mark.parametrize('op,a,b,expected', [
        ('eq',  5, '5', True),
        ('eq',  5, '6', False),
        ('neq', 5, '6', True),
        ('lt',  5, '10', True),
        ('lt',  5, '3',  False),
        ('lte', 5, '5', True),
        ('gt',  5, '3', True),
        ('gte', 5, '5', True),
    ])
    def test_numeric_operators(self, op, a, b, expected):
        # condition_value is always a string at storage time
        assert _evaluate_condition(a, op, b, 'integer') is expected

    def test_string_eq(self):
        assert _evaluate_condition('externo', 'eq', 'externo', 'string') is True
        assert _evaluate_condition('externo', 'eq', 'interno', 'string') is False

    def test_dates_compare(self):
        assert _evaluate_condition(datetime(2026, 5, 1), 'gt', '2026-01-01', 'date') is True
        assert _evaluate_condition(datetime(2026, 5, 1), 'lt', '2026-01-01', 'date') is False

    def test_value_none_falsifies_non_empty_operators(self):
        # Non-presence operators short-circuit when value is None
        assert _evaluate_condition(None, 'eq',  'whatever', 'string') is False
        assert _evaluate_condition(None, 'gt',  '5',         'integer') is False

    def test_malformed_threshold_returns_false(self):
        # Field is integer but threshold is 'abc' → coercion fails → rule skipped
        assert _evaluate_condition(5, 'gt', 'abc', 'integer') is False

    def test_unknown_operator_returns_false(self):
        assert _evaluate_condition(5, 'wat', '5', 'integer') is False

# ── _check_assertion ──────────────────────────────────────────────────────────

class TestCheckAssertion:
    def test_required_passes_when_value_present(self):
        assert _check_assertion('x', 'required', {}, 'string') is True

    def test_required_fails_when_value_none(self):
        assert _check_assertion(None, 'required', {}, 'string') is False

    def test_must_be_empty_passes_only_when_none(self):
        assert _check_assertion(None, 'must_be_empty', {}, 'string') is True
        assert _check_assertion('x',  'must_be_empty', {}, 'string') is False

    def test_min_value_with_int_field(self):
        assert _check_assertion(5,  'min_value', {'min': '0'}, 'integer') is True
        assert _check_assertion(-1, 'min_value', {'min': '0'}, 'integer') is False

    def test_max_value_with_decimal_field(self):
        assert _check_assertion(0.5, 'max_value', {'max': '1.0'}, 'decimal') is True
        assert _check_assertion(1.5, 'max_value', {'max': '1.0'}, 'decimal') is False

    def test_allowed_values_match(self):
        params = {'values': ['ACTIVO', 'INACTIVO']}
        assert _check_assertion('ACTIVO',    'allowed_values', params, 'string') is True
        assert _check_assertion('PENDIENTE', 'allowed_values', params, 'string') is False

    def test_min_value_when_target_is_none_fails(self):
        assert _check_assertion(None, 'min_value',      {'min': '0'},  'integer') is False
        assert _check_assertion(None, 'allowed_values', {'values': ['x']}, 'string') is False

    def test_min_value_with_malformed_param_skips_rule(self):
        # When the param can't be coerced, the rule is silently ignored (returns True).
        assert _check_assertion(5, 'min_value', {'min': 'abc'}, 'integer') is True

    def test_unknown_assertion_is_no_op(self):
        assert _check_assertion('x', 'wat_ever', {}, 'string') is True

# ── Integration: ValidationService.validate(conditional_rules=…) ─────────────

@pytest.fixture
def svc() -> ValidationService:
    return ValidationService()

class TestConditionalIntegration:
    def test_required_when_condition_holds(self, svc, make_field, make_conditional_rule, make_df):
        f_tipo = make_field('tipo', field_type='string')
        f_prov = make_field('proveedor', field_type='string')
        cr = make_conditional_rule(
            f_tipo, 'eq', f_prov, 'required', condition_value='externo',
        )
        df = make_df([
            {'tipo': 'externo', 'proveedor': 'ACME'},   # OK: condition holds + assertion passes
            {'tipo': 'externo', 'proveedor': ''},       # FAIL: condition holds + proveedor empty
            {'tipo': 'interno', 'proveedor': ''},       # OK: condition not met → no check
        ])
        result = svc.validate(df, [f_tipo, f_prov], conditional_rules=[cr])
        codes = [e.error_code for e in result.errors]
        assert codes.count('CONDITIONAL_FAIL') == 1
        assert result.valid_count == 2

    def test_must_be_empty_when_condition_holds(self, svc, make_field, make_conditional_rule, make_df):
        f_estado = make_field('estado', field_type='string')
        f_baja   = make_field('fecha_baja', field_type='date')
        cr = make_conditional_rule(
            f_estado, 'eq', f_baja, 'must_be_empty', condition_value='ACTIVO',
        )
        df = make_df([
            {'estado': 'ACTIVO',   'fecha_baja': ''},              # OK
            {'estado': 'ACTIVO',   'fecha_baja': '2026-01-01'},    # FAIL
            {'estado': 'INACTIVO', 'fecha_baja': '2026-01-01'},    # OK (condition not met)
        ])
        result = svc.validate(df, [f_estado, f_baja], conditional_rules=[cr])
        assert sum(1 for e in result.errors if e.error_code == 'CONDITIONAL_FAIL') == 1

    def test_min_value_with_boolean_trigger(self, svc, make_field, make_conditional_rule, make_df):
        f_flag    = make_field('tiene_descuento', field_type='boolean')
        f_pct     = make_field('porcentaje', field_type='decimal')
        cr = make_conditional_rule(
            f_flag, 'eq', f_pct, 'min_value',
            condition_value='true', target_params={'min': '0.01'},
        )
        df = make_df([
            {'tiene_descuento': 'true',  'porcentaje': '5.0'},   # OK
            {'tiene_descuento': 'true',  'porcentaje': '0'},     # FAIL (< 0.01)
            {'tiene_descuento': 'false', 'porcentaje': '0'},     # OK (condition not met)
            {'tiene_descuento': 'true',  'porcentaje': ''},
        ])
        result = svc.validate(df, [f_flag, f_pct], conditional_rules=[cr])
        cond_fails = [e for e in result.errors if e.error_code == 'CONDITIONAL_FAIL']
        assert len(cond_fails) == 2

    def test_is_not_empty_trigger(self, svc, make_field, make_conditional_rule, make_df):
        f_codigo = make_field('codigo', field_type='string')
        f_cif    = make_field('cif', field_type='string')
        cr = make_conditional_rule(
            f_codigo, 'is_not_empty', f_cif, 'required',
        )
        df = make_df([
            {'codigo': 'ABC', 'cif': 'A28015865'},   # OK
            {'codigo': 'ABC', 'cif': ''},            # FAIL
            {'codigo': '',    'cif': ''},            # OK (condition not met)
        ])
        result = svc.validate(df, [f_codigo, f_cif], conditional_rules=[cr])
        assert sum(1 for e in result.errors if e.error_code == 'CONDITIONAL_FAIL') == 1

    def test_allowed_values_assertion(self, svc, make_field, make_conditional_rule, make_df):
        f_pais = make_field('pais', field_type='string')
        f_div  = make_field('divisa', field_type='string')
        cr = make_conditional_rule(
            f_pais, 'eq', f_div, 'allowed_values',
            condition_value='ES', target_params={'values': ['EUR']},
        )
        df = make_df([
            {'pais': 'ES', 'divisa': 'EUR'},   # OK
            {'pais': 'ES', 'divisa': 'USD'},   # FAIL
            {'pais': 'US', 'divisa': 'USD'},   # OK (condition not met)
        ])
        result = svc.validate(df, [f_pais, f_div], conditional_rules=[cr])
        assert sum(1 for e in result.errors if e.error_code == 'CONDITIONAL_FAIL') == 1

    def test_inactive_rule_is_ignored(self, svc, make_field, make_conditional_rule, make_df):
        f_a = make_field('a', field_type='string')
        f_b = make_field('b', field_type='string')
        cr = make_conditional_rule(
            f_a, 'eq', f_b, 'required',
            condition_value='X', is_active=False,
        )
        df = make_df([{'a': 'X', 'b': ''}])  # would fail if rule were active
        result = svc.validate(df, [f_a, f_b], conditional_rules=[cr])
        assert not any(e.error_code == 'CONDITIONAL_FAIL' for e in result.errors)

    def test_severity_warning_does_not_block_row(self, svc, make_field, make_conditional_rule, make_df):
        f_a = make_field('a', field_type='string')
        f_b = make_field('b', field_type='string')
        cr = make_conditional_rule(
            f_a, 'eq', f_b, 'required',
            condition_value='X', severity='warning',
        )
        df = make_df([{'a': 'X', 'b': ''}])
        result = svc.validate(df, [f_a, f_b], conditional_rules=[cr])
        cond_errs = [e for e in result.errors if e.error_code == 'CONDITIONAL_FAIL']
        assert cond_errs and all(e.severity == 'warning' for e in cond_errs)
        assert result.valid_count == 1   # warning does not block

    def test_custom_message_overrides_default(self, svc, make_field, make_conditional_rule, make_df):
        f_a = make_field('a', field_type='string')
        f_b = make_field('b', field_type='string')
        cr = make_conditional_rule(
            f_a, 'eq', f_b, 'required',
            condition_value='X',
            custom_message='Cuando el caso A se da, B es necesario.',
        )
        df = make_df([{'a': 'X', 'b': ''}])
        result = svc.validate(df, [f_a, f_b], conditional_rules=[cr])
        cond = next(e for e in result.errors if e.error_code == 'CONDITIONAL_FAIL')
        assert cond.message == 'Cuando el caso A se da, B es necesario.'

    def test_no_param_means_no_evaluation(self, svc, make_field, make_df):
        """Backwards compatibility: not passing conditional_rules must work fine."""
        f = make_field('codigo', field_type='string')
        df = make_df([{'codigo': 'ABC'}])
        result = svc.validate(df, [f])   # no conditional_rules kwarg
        assert result.error_count == 0

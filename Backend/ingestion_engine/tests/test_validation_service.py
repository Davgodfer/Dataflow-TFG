"""
Integration tests for ValidationService.validate().

These exercise the full pipeline (required → coerce → geo range → legacy
regex → pre rules → unique_batch → row duplicates) using lightweight fakes
that imitate TemplateField and FieldValidationRule. No DB access required.
"""
import pytest

from ingestion_engine.services.validation_service import ValidationService

from .conftest import errors_for, has_error

@pytest.fixture
def svc() -> ValidationService:
    return ValidationService()

# ── 1. REQUIRED ───────────────────────────────────────────────────────────────

class TestRequired:
    def test_required_empty_produces_error(self, svc, make_field, make_df):
        f = make_field('codigo', field_type='string', is_required=True)
        df = make_df([{'codigo': ''}])
        result = svc.validate(df, [f])
        assert has_error(result, 'REQUIRED_MISSING', column='codigo')
        assert result.valid_count == 0

    def test_required_with_value_passes(self, svc, make_field, make_df):
        f = make_field('codigo', field_type='string', is_required=True)
        df = make_df([{'codigo': 'ABC123'}])
        result = svc.validate(df, [f])
        assert result.error_count == 0
        assert result.valid_count == 1

    def test_optional_empty_does_not_error(self, svc, make_field, make_df):
        f = make_field('comentario', field_type='string', is_required=False)
        df = make_df([{'comentario': ''}])
        result = svc.validate(df, [f])
        assert result.error_count == 0

# ── 2. STRING ─────────────────────────────────────────────────────────────────

class TestString:
    def test_string_strips_whitespace(self, svc, make_field, make_df):
        f = make_field('nombre', field_type='string')
        df = make_df([{'nombre': '  David  '}])
        result = svc.validate(df, [f])
        assert result.valid_rows[0]['nombre'] == 'David'

    def test_min_length_violation(self, svc, make_field, make_rule, make_df):
        f = make_field('codigo', field_type='string',
                       rules=[make_rule('min_length', params={'min': 5})])
        df = make_df([{'codigo': 'AB'}])
        result = svc.validate(df, [f])
        assert has_error(result, 'MIN_LENGTH_FAIL')

    def test_max_length_violation(self, svc, make_field, make_rule, make_df):
        f = make_field('codigo', field_type='string',
                       rules=[make_rule('max_length', params={'max': 3})])
        df = make_df([{'codigo': 'ABCDEF'}])
        result = svc.validate(df, [f])
        assert has_error(result, 'MAX_LENGTH_FAIL')

    def test_regex_via_rule(self, svc, make_field, make_rule, make_df):
        f = make_field('matricula', field_type='string',
                       rules=[make_rule('regex', params={'pattern': r'^[A-Z]{2}\d{4}$'})])
        df = make_df([
            {'matricula': 'AB1234'},  # OK
            {'matricula': 'abc12'},   # FAIL
        ])
        result = svc.validate(df, [f])
        assert result.valid_count == 1
        assert has_error(result, 'REGEX_FAIL')

# ── 3. INTEGER / DECIMAL ──────────────────────────────────────────────────────

class TestNumeric:
    def test_integer_happy(self, svc, make_field, make_df):
        f = make_field('cantidad', field_type='integer')
        df = make_df([{'cantidad': '42'}, {'cantidad': '7'}])
        result = svc.validate(df, [f])
        assert result.valid_count == 2
        assert result.valid_rows[0]['cantidad'] == 42

    def test_integer_invalid_raises_type_mismatch(self, svc, make_field, make_df):
        f = make_field('cantidad', field_type='integer')
        df = make_df([{'cantidad': 'abc'}])
        result = svc.validate(df, [f])
        errs = errors_for(result, 'TYPE_MISMATCH')
        assert len(errs) == 1
        # Hint must reference the type
        assert 'entero' in errs[0].message

    def test_decimal_with_comma(self, svc, make_field, make_df):
        f = make_field('precio', field_type='decimal')
        df = make_df([{'precio': '3,14'}])
        result = svc.validate(df, [f])
        assert result.valid_rows[0]['precio'] == pytest.approx(3.14)

    def test_min_value_numeric_violation(self, svc, make_field, make_rule, make_df):
        f = make_field('edad', field_type='integer',
                       rules=[make_rule('min_value', params={'min': 18})])
        df = make_df([{'edad': '15'}])
        result = svc.validate(df, [f])
        assert has_error(result, 'MIN_VALUE_FAIL')

    def test_max_value_decimal_violation(self, svc, make_field, make_rule, make_df):
        f = make_field('precio', field_type='decimal',
                       rules=[make_rule('max_value', params={'max': 100})])
        df = make_df([{'precio': '150.5'}])
        result = svc.validate(df, [f])
        assert has_error(result, 'MAX_VALUE_FAIL')

# ── 4. DATE / DATETIME ────────────────────────────────────────────────────────

class TestDate:
    @pytest.mark.parametrize('raw', ['2026-05-01', '01/05/2026', '01-05-2026'])
    def test_date_multiple_formats_accepted(self, svc, make_field, make_df, raw):
        f = make_field('fecha', field_type='date')
        df = make_df([{'fecha': raw}])
        result = svc.validate(df, [f])
        assert result.valid_count == 1

    def test_date_invalid_format(self, svc, make_field, make_df):
        f = make_field('fecha', field_type='date')
        df = make_df([{'fecha': 'hace dos semanas'}])
        result = svc.validate(df, [f])
        assert has_error(result, 'TYPE_MISMATCH')

    def test_date_min_value(self, svc, make_field, make_rule, make_df):
        f = make_field('fecha', field_type='date',
                       rules=[make_rule('min_value', params={'min': '2026-01-01'})])
        df = make_df([
            {'fecha': '2025-12-31'},   # FAIL
            {'fecha': '2026-06-15'},   # OK
        ])
        result = svc.validate(df, [f])
        assert result.valid_count == 1
        assert has_error(result, 'MIN_VALUE_FAIL')

# ── 5. TIME ───────────────────────────────────────────────────────────────────

class TestTime:
    def test_time_happy(self, svc, make_field, make_df):
        f = make_field('hora', field_type='time')
        df = make_df([{'hora': '10:30'}, {'hora': '15:45:00'}])
        result = svc.validate(df, [f])
        assert result.valid_count == 2

    def test_time_invalid(self, svc, make_field, make_df):
        f = make_field('hora', field_type='time')
        df = make_df([{'hora': '25:00'}])
        result = svc.validate(df, [f])
        assert has_error(result, 'TYPE_MISMATCH')

    def test_time_bounds(self, svc, make_field, make_rule, make_df):
        """Jornada laboral: hora entre 08:00 y 18:00."""
        f = make_field('entrada', field_type='time', rules=[
            make_rule('min_value', params={'min': '08:00'}, order=1),
            make_rule('max_value', params={'max': '18:00'}, order=2),
        ])
        df = make_df([
            {'entrada': '07:30'},   # MIN_VALUE_FAIL
            {'entrada': '09:00'},   # OK
            {'entrada': '19:00'},   # MAX_VALUE_FAIL
        ])
        result = svc.validate(df, [f])
        assert result.valid_count == 1
        assert has_error(result, 'MIN_VALUE_FAIL')
        assert has_error(result, 'MAX_VALUE_FAIL')

# ── 6. BOOLEAN ────────────────────────────────────────────────────────────────

class TestBoolean:
    def test_truthy_values_coerce_true(self, svc, make_field, make_df):
        f = make_field('activo', field_type='boolean')
        df = make_df([{'activo': v} for v in ['true', '1', 'yes', 'sí', 'si', 'y']])
        result = svc.validate(df, [f])
        assert result.valid_count == 6
        for row in result.valid_rows:
            assert row['activo'] is True

    def test_falsy_values_coerce_false(self, svc, make_field, make_df):
        f = make_field('activo', field_type='boolean')
        df = make_df([{'activo': v} for v in ['false', '0', 'no']])
        result = svc.validate(df, [f])
        assert result.valid_count == 3
        for row in result.valid_rows:
            assert row['activo'] is False

# ── 7. LATITUDE / LONGITUDE ───────────────────────────────────────────────────

class TestGeographic:
    @pytest.mark.parametrize('raw', ['40.4168', '40,4168', '0', '90', '-90'])
    def test_latitude_valid_range(self, svc, make_field, make_df, raw):
        f = make_field('lat', field_type='latitude')
        df = make_df([{'lat': raw}])
        result = svc.validate(df, [f])
        assert result.valid_count == 1, f"Failed for raw={raw!r}"

    @pytest.mark.parametrize('raw', ['90.0001', '-90.0001', '91', '-180'])
    def test_latitude_out_of_range(self, svc, make_field, make_df, raw):
        f = make_field('lat', field_type='latitude')
        df = make_df([{'lat': raw}])
        result = svc.validate(df, [f])
        assert has_error(result, 'GEO_RANGE_FAIL'), f"Failed for raw={raw!r}"

    def test_latitude_invalid_text_is_type_mismatch(self, svc, make_field, make_df):
        f = make_field('lat', field_type='latitude')
        df = make_df([{'lat': 'abc'}])
        result = svc.validate(df, [f])
        # 'abc' fails coercion → TYPE_MISMATCH (not GEO_RANGE_FAIL)
        assert has_error(result, 'TYPE_MISMATCH')
        assert not has_error(result, 'GEO_RANGE_FAIL')

    @pytest.mark.parametrize('raw', ['-3.7038', '0', '180', '-180', '151,2093'])
    def test_longitude_valid_range(self, svc, make_field, make_df, raw):
        f = make_field('lon', field_type='longitude')
        df = make_df([{'lon': raw}])
        result = svc.validate(df, [f])
        assert result.valid_count == 1, f"Failed for raw={raw!r}"

    @pytest.mark.parametrize('raw', ['180.0001', '-180.0001', '999'])
    def test_longitude_out_of_range(self, svc, make_field, make_df, raw):
        f = make_field('lon', field_type='longitude')
        df = make_df([{'lon': raw}])
        result = svc.validate(df, [f])
        assert has_error(result, 'GEO_RANGE_FAIL'), f"Failed for raw={raw!r}"

# ── 8. EMAIL / URL FORMAT (rules) ─────────────────────────────────────────────

class TestEmailUrlRules:
    def test_email_format_in_full_pipeline(self, svc, make_field, make_rule, make_df):
        f = make_field('email', field_type='string',
                       rules=[make_rule('email_format')])
        df = make_df([
            {'email': 'david@upm.es'},   # OK
            {'email': 'invalid'},        # FAIL
        ])
        result = svc.validate(df, [f])
        assert result.valid_count == 1
        assert has_error(result, 'EMAIL_FORMAT_FAIL')

    def test_url_format_in_full_pipeline(self, svc, make_field, make_rule, make_df):
        f = make_field('web', field_type='string',
                       rules=[make_rule('url_format')])
        df = make_df([
            {'web': 'https://example.com'},
            {'web': 'no-es-url'},
        ])
        result = svc.validate(df, [f])
        assert result.valid_count == 1
        assert has_error(result, 'URL_FORMAT_FAIL')

# ── 9. ALLOWED VALUES ─────────────────────────────────────────────────────────

class TestAllowedValuesIntegration:
    def test_allowed_values_pass_and_fail(self, svc, make_field, make_rule, make_df):
        f = make_field('estado', field_type='string', rules=[
            make_rule('allowed_values', params={'values': ['ACTIVO', 'INACTIVO']}),
        ])
        df = make_df([
            {'estado': 'ACTIVO'},
            {'estado': 'PENDIENTE'},
        ])
        result = svc.validate(df, [f])
        assert result.valid_count == 1
        assert has_error(result, 'ALLOWED_VALUES_FAIL')

# ── 10. UNIQUE BATCH ──────────────────────────────────────────────────────────

class TestUniqueBatch:
    def test_unique_batch_detects_duplicates(self, svc, make_field, make_rule, make_df):
        f = make_field('email', field_type='string',
                       rules=[make_rule('unique_batch')])
        df = make_df([
            {'email': 'a@b.com'},
            {'email': 'b@c.com'},
            {'email': 'a@b.com'},   # duplicate
        ])
        result = svc.validate(df, [f])
        assert has_error(result, 'UNIQUE_BATCH_FAIL')
        # Two unique rows pass, the duplicate fails as 'error' severity
        assert result.valid_count == 2

# ── 11. ROW-LEVEL DUPLICATE (key fields) ──────────────────────────────────────

class TestRowDuplicates:
    def test_multi_column_key_duplicate(self, svc, make_field, make_df):
        f1 = make_field('curso', field_type='string')
        f2 = make_field('alumno', field_type='string')
        df = make_df([
            {'curso': 'A', 'alumno': 'David'},
            {'curso': 'A', 'alumno': 'David'},   # duplicate (warning)
            {'curso': 'B', 'alumno': 'David'},
        ])
        result = svc.validate(df, [f1, f2], duplicate_key_fields=['curso', 'alumno'])
        assert result.duplicate_count == 1
        assert has_error(result, 'DUPLICATE')

# ── 12. SUMMARY METRICS ───────────────────────────────────────────────────────

class TestTimeIntervalIntegration:
    """ """

    def test_workday_rule_blocks_weekend_row(self, svc, make_field, make_rule, make_df):
        f = make_field('entrada', field_type='datetime', rules=[
            make_rule('time_interval', params={
                'weekdays': [0, 1, 2, 3, 4],
                'time_from': '08:00', 'time_to': '18:00',
            }),
        ])
        df = make_df([
            {'entrada': '2026-05-04 09:30:00'},  # Monday OK
            {'entrada': '2026-05-09 10:00:00'},  # Saturday → fail
            {'entrada': '2026-05-04 22:00:00'},  # Monday but late → fail
        ])
        result = svc.validate(df, [f])
        assert result.valid_count == 1
        assert has_error(result, 'TIME_INTERVAL_FAIL')
        assert sum(1 for e in result.errors if e.error_code == 'TIME_INTERVAL_FAIL') == 2

class TestStatisticalOutlierIntegration:
    """ """

    def test_zscore_flags_extreme_value_in_batch(self, svc, make_field, make_rule, make_df):
        f = make_field('precio', field_type='decimal', rules=[
            make_rule('statistical_outlier',
                      params={'method': 'zscore', 'threshold': 3.0},
                      severity='warning'),
        ])
        rows = [{'precio': '10.0'}] * 30 + [{'precio': '500.0'}]   # one extreme outlier
        result = svc.validate(make_df(rows), [f])
        assert has_error(result, 'STATISTICAL_OUTLIER', column='precio')

    def test_no_outlier_when_distribution_is_uniform(self, svc, make_field, make_rule, make_df):
        f = make_field('precio', field_type='decimal', rules=[
            make_rule('statistical_outlier', params={'method': 'zscore', 'threshold': 3.0}),
        ])
        df = make_df([{'precio': str(10 + (i % 3))} for i in range(30)])
        result = svc.validate(df, [f])
        assert not has_error(result, 'STATISTICAL_OUTLIER')

    def test_pct_deviation_method(self, svc, make_field, make_rule, make_df):
        f = make_field('cantidad', field_type='integer', rules=[
            make_rule('statistical_outlier',
                      params={'method': 'pct_deviation', 'threshold': 20},
                      severity='warning'),
        ])
        # Mean ≈ 100, value of 200 is 100% off the mean → outlier with threshold=20%
        rows = [{'cantidad': '100'}] * 20 + [{'cantidad': '200'}]
        result = svc.validate(make_df(rows), [f])
        assert has_error(result, 'STATISTICAL_OUTLIER')

    def test_outlier_emits_warning_severity(self, svc, make_field, make_rule, make_df):
        f = make_field('precio', field_type='decimal', rules=[
            make_rule('statistical_outlier',
                      params={'method': 'zscore', 'threshold': 3.0},
                      severity='warning'),
        ])
        rows = [{'precio': '10'}] * 20 + [{'precio': '999'}]
        result = svc.validate(make_df(rows), [f])
        outliers = [e for e in result.errors if e.error_code == 'STATISTICAL_OUTLIER']
        assert outliers and all(e.severity == 'warning' for e in outliers)
        # Warning-severity errors do not block the row from being valid.
        assert result.valid_count == 21

class TestSummary:
    def test_summary_counts(self, svc, make_field, make_df):
        f = make_field('cantidad', field_type='integer', is_required=True)
        df = make_df([
            {'cantidad': '10'},
            {'cantidad': '20'},
            {'cantidad': 'abc'},   # TYPE_MISMATCH
            {'cantidad': ''},      # REQUIRED_MISSING
        ])
        result = svc.validate(df, [f])
        s = result.summary
        assert s.total_rows == 4
        assert s.valid_rows == 2
        assert s.error_rows == 2
        assert s.errors_by_type.get('TYPE_MISMATCH') == 1
        assert s.errors_by_type.get('REQUIRED_MISSING') == 1
        assert s.error_rate_pct == 50.0

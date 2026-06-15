"""
Pure unit tests for type coercion in validation_service.

These tests do not touch the ValidationService class directly; they exercise
the building blocks (TYPE_COERCERS, _parse_date, _parse_time,
_build_type_error_message) so that failures are localised to coercion logic.
"""
from datetime import datetime, time as dt_time

import pytest

from ingestion_engine.services.validation_service import (
    TYPE_COERCERS,
    _build_type_error_message,
    _parse_date,
    _parse_time,
)


# ── string ────────────────────────────────────────────────────────────────────

class TestStringCoercer:
    def test_string_simple(self):
        assert TYPE_COERCERS['string']('hola') == 'hola'

    def test_string_strips_whitespace(self):
        assert TYPE_COERCERS['string']('  hola  ') == 'hola'

    def test_string_from_int(self):
        assert TYPE_COERCERS['string'](42) == '42'


# ── integer ───────────────────────────────────────────────────────────────────

class TestIntegerCoercer:
    @pytest.mark.parametrize('raw,expected', [
        ('42', 42),
        ('  42  ', 42),
        ('-7', -7),
        ('3.0', 3),
        ('1.000', 1),
    ])
    def test_integer_happy(self, raw, expected):
        assert TYPE_COERCERS['integer'](raw) == expected

    @pytest.mark.parametrize('raw', ['hola', '', 'abc123', '3.14abc'])
    def test_integer_invalid_raises(self, raw):
        with pytest.raises((ValueError, TypeError)):
            TYPE_COERCERS['integer'](raw)


# ── decimal ───────────────────────────────────────────────────────────────────

class TestDecimalCoercer:
    @pytest.mark.parametrize('raw,expected', [
        ('3.14', 3.14),
        ('3,14', 3.14),       # locale ES: comma as decimal separator
        ('  3.14  ', 3.14),
        ('-0.5', -0.5),
        ('100', 100.0),
    ])
    def test_decimal_happy(self, raw, expected):
        assert TYPE_COERCERS['decimal'](raw) == pytest.approx(expected)

    @pytest.mark.parametrize('raw', ['abc', '', '3.14.15'])
    def test_decimal_invalid_raises(self, raw):
        with pytest.raises((ValueError, TypeError)):
            TYPE_COERCERS['decimal'](raw)


# ── date / datetime ───────────────────────────────────────────────────────────

class TestDateCoercer:
    @pytest.mark.parametrize('raw', [
        '01/05/2026',
        '2026-05-01',
        '01-05-2026',
        '20260501',
    ])
    def test_date_accepts_multiple_formats(self, raw):
        result = _parse_date(raw)
        assert result.year == 2026
        assert result.month == 5
        assert result.day == 1

    def test_datetime_with_time(self):
        result = _parse_date('2026-05-01 10:30:00')
        assert result == datetime(2026, 5, 1, 10, 30, 0)

    @pytest.mark.parametrize('raw', [
        'no es fecha',
        '32/13/2026',     # invalid month and day
        '',
        '2026/13/01',     # invalid month
    ])
    def test_date_invalid_raises(self, raw):
        with pytest.raises(ValueError):
            _parse_date(raw)


# ── time ──────────────────────────────────────────────────────────────────────

class TestTimeCoercer:
    @pytest.mark.parametrize('raw,expected', [
        ('10:30:00', dt_time(10, 30, 0)),
        ('10:30',    dt_time(10, 30, 0)),
        ('00:00:00', dt_time(0, 0, 0)),
        ('23:59:59', dt_time(23, 59, 59)),
        ('10:30 AM', dt_time(10, 30, 0)),
        ('10:30 PM', dt_time(22, 30, 0)),
    ])
    def test_time_happy(self, raw, expected):
        assert _parse_time(raw) == expected

    @pytest.mark.parametrize('raw', [
        '25:00',          # hour out of range
        '10:60',          # minute out of range
        'noon',
        '',
        '10-30-00',       # wrong separator
    ])
    def test_time_invalid_raises(self, raw):
        with pytest.raises(ValueError):
            _parse_time(raw)


# ── boolean ───────────────────────────────────────────────────────────────────

class TestBooleanCoercer:
    @pytest.mark.parametrize('raw', [
        'true', 'True', 'TRUE', '1', 'yes', 'YES',
        'sí', 'si', 'Sí', 'y', 'Y',
    ])
    def test_boolean_truthy(self, raw):
        assert TYPE_COERCERS['boolean'](raw) is True

    @pytest.mark.parametrize('raw', [
        'false', 'False', '0', 'no', 'NO',
        # The current coercer is a whitelist: anything not in the truthy list
        # becomes False (no exception). Documented behaviour.
        'foo', '', '   ',
    ])
    def test_boolean_falsy(self, raw):
        assert TYPE_COERCERS['boolean'](raw) is False


# ── latitude / longitude ──────────────────────────────────────────────────────

class TestGeoCoercers:
    @pytest.mark.parametrize('coercer_key,raw,expected', [
        ('latitude',  '40.4168',   40.4168),
        ('latitude',  '40,4168',   40.4168),
        ('latitude',  ' -33.86 ', -33.86),
        ('latitude',  '0',          0.0),
        ('longitude', '-3.7038',   -3.7038),
        ('longitude', '151,2093',  151.2093),
        ('longitude', '180',        180.0),
    ])
    def test_geo_happy(self, coercer_key, raw, expected):
        assert TYPE_COERCERS[coercer_key](raw) == pytest.approx(expected)

    @pytest.mark.parametrize('coercer_key', ['latitude', 'longitude'])
    @pytest.mark.parametrize('raw', ['abc', '', 'N/A'])
    def test_geo_invalid_raises(self, coercer_key, raw):
        with pytest.raises((ValueError, TypeError)):
            TYPE_COERCERS[coercer_key](raw)

    def test_geo_does_not_enforce_range(self):
        """Range check belongs to ValidationService.validate (GEO_RANGE_FAIL),
        not to the coercer. A value of 999 is parsed as float without error."""
        assert TYPE_COERCERS['latitude']('999') == 999.0
        assert TYPE_COERCERS['longitude']('-999') == -999.0


# ── error message hints ───────────────────────────────────────────────────────

class TestTypeErrorMessages:
    @pytest.mark.parametrize('field_type,expected_substring', [
        ('integer',   'número entero'),
        ('decimal',   'número decimal'),
        ('date',      'formato de fecha'),
        ('datetime',  'formato de fecha/hora'),
        ('boolean',   'booleano'),
        ('time',      'formato de hora'),
        ('latitude',  'latitud'),
        ('longitude', 'longitud'),
    ])
    def test_hint_present_per_type(self, field_type, expected_substring):
        msg = _build_type_error_message('xx', field_type)
        assert expected_substring in msg
        assert "'xx'" in msg

    def test_unknown_type_falls_back_to_generic(self):
        msg = _build_type_error_message('xx', 'totally_unknown')
        assert 'totally_unknown' in msg
        assert "'xx'" in msg

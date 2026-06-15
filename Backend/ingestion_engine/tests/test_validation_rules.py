"""
Unit tests for the rule-application engine: _apply_rule().

Each test isolates one rule_type and one branch of behaviour. We bypass
ValidationService and call _apply_rule() directly — this keeps failures
localised to the rule being exercised.

_apply_rule receives a coerced value (already a Python object of the right
type) and returns either None (rule passed) or a RowError (rule violated).
"""
from datetime import datetime, time as dt_time

import pytest

from ingestion_engine.services.validation_service import _apply_rule

# ── Test helpers ──────────────────────────────────────────────────────────────

def apply(rule, coerced, raw='?', row=2, dest='campo'):
    """Shorthand for _apply_rule with sensible defaults."""
    return _apply_rule(rule, coerced, raw, row, dest)

# ── required ──────────────────────────────────────────────────────────────────

class TestRequiredRule:
    def test_required_empty_string_fails(self, make_rule):
        err = apply(make_rule('required'), '')
        assert err is not None
        assert err.error_code == 'REQUIRED_MISSING'

    def test_required_none_fails(self, make_rule):
        err = apply(make_rule('required'), None)
        assert err is not None
        assert err.error_code == 'REQUIRED_MISSING'

    def test_required_value_passes(self, make_rule):
        assert apply(make_rule('required'), 'hola') is None

    def test_required_zero_passes(self, make_rule):
        # 0 is a valid non-empty value
        assert apply(make_rule('required'), 0) is None

# ── min_length / max_length ───────────────────────────────────────────────────

class TestLengthRules:
    def test_min_length_violation(self, make_rule):
        err = apply(make_rule('min_length', params={'min': 5}), 'abc')
        assert err and err.error_code == 'MIN_LENGTH_FAIL'

    def test_min_length_exact_passes(self, make_rule):
        assert apply(make_rule('min_length', params={'min': 3}), 'abc') is None

    def test_max_length_violation(self, make_rule):
        err = apply(make_rule('max_length', params={'max': 3}), 'abcdef')
        assert err and err.error_code == 'MAX_LENGTH_FAIL'

    def test_max_length_exact_passes(self, make_rule):
        assert apply(make_rule('max_length', params={'max': 3}), 'abc') is None

# ── min_value / max_value (numeric) ───────────────────────────────────────────

class TestNumericBoundsRules:
    def test_min_value_numeric_violation(self, make_rule):
        err = apply(make_rule('min_value', params={'min': 10}), 5)
        assert err and err.error_code == 'MIN_VALUE_FAIL'

    def test_min_value_numeric_exact_passes(self, make_rule):
        assert apply(make_rule('min_value', params={'min': 10}), 10) is None

    def test_max_value_numeric_violation(self, make_rule):
        err = apply(make_rule('max_value', params={'max': 100}), 250)
        assert err and err.error_code == 'MAX_VALUE_FAIL'

    def test_max_value_numeric_decimal(self, make_rule):
        err = apply(make_rule('max_value', params={'max': 10.5}), 10.6)
        assert err and err.error_code == 'MAX_VALUE_FAIL'

# ── min_value / max_value (datetime) ──────────────────────────────────────────

class TestDateBoundsRules:
    def test_min_value_date_violation(self, make_rule):
        rule = make_rule('min_value', params={'min': '2026-01-01'})
        err = apply(rule, datetime(2025, 12, 31))
        assert err and err.error_code == 'MIN_VALUE_FAIL'

    def test_min_value_date_passes(self, make_rule):
        rule = make_rule('min_value', params={'min': '2026-01-01'})
        assert apply(rule, datetime(2026, 1, 1)) is None
        assert apply(rule, datetime(2026, 6, 15)) is None

    def test_max_value_date_violation(self, make_rule):
        rule = make_rule('max_value', params={'max': '2026-12-31'})
        err = apply(rule, datetime(2027, 1, 1))
        assert err and err.error_code == 'MAX_VALUE_FAIL'

# ── min_value / max_value (time) ──────────────────────────────────────────────

class TestTimeBoundsRules:
    def test_min_value_time_violation(self, make_rule):
        rule = make_rule('min_value', params={'min': '08:00'})
        err = apply(rule, dt_time(7, 30))
        assert err and err.error_code == 'MIN_VALUE_FAIL'

    def test_min_value_time_passes(self, make_rule):
        rule = make_rule('min_value', params={'min': '08:00'})
        assert apply(rule, dt_time(8, 0)) is None
        assert apply(rule, dt_time(15, 30)) is None

    def test_max_value_time_violation(self, make_rule):
        rule = make_rule('max_value', params={'max': '18:00'})
        err = apply(rule, dt_time(19, 0))
        assert err and err.error_code == 'MAX_VALUE_FAIL'

# ── regex ─────────────────────────────────────────────────────────────────────

class TestRegexRule:
    def test_regex_match_passes(self, make_rule):
        rule = make_rule('regex', params={'pattern': r'^[A-Z]{2}\d{4}$'})
        assert apply(rule, 'AB1234') is None

    def test_regex_mismatch_fails(self, make_rule):
        rule = make_rule('regex', params={'pattern': r'^[A-Z]+$'})
        err = apply(rule, 'abc123')
        assert err and err.error_code == 'REGEX_FAIL'

    def test_regex_invalid_pattern_logs_invalid_rule(self, make_rule):
        # An unbalanced parenthesis is a syntax error in the pattern.
        rule = make_rule('regex', params={'pattern': '('})
        err = apply(rule, 'value')
        assert err and err.error_code == 'INVALID_RULE'

# ── allowed_values ────────────────────────────────────────────────────────────

class TestAllowedValuesRule:
    def test_allowed_value_passes(self, make_rule):
        rule = make_rule('allowed_values', params={'values': ['A', 'B', 'C']})
        assert apply(rule, 'B') is None

    def test_disallowed_value_fails(self, make_rule):
        rule = make_rule('allowed_values', params={'values': ['A', 'B', 'C']})
        err = apply(rule, 'X')
        assert err and err.error_code == 'ALLOWED_VALUES_FAIL'
        # The allowed list should be visible in the error message for UX.
        assert 'A' in err.message and 'B' in err.message

    def test_allowed_values_compares_string_form(self, make_rule):
        # values stored as ints; coerced as int → str(int) compared
        rule = make_rule('allowed_values', params={'values': [1, 2, 3]})
        assert apply(rule, 2) is None
        err = apply(rule, 9)
        assert err and err.error_code == 'ALLOWED_VALUES_FAIL'

# ── email_format ──────────────────────────────────────────────────────────────

class TestEmailFormatRule:
    @pytest.mark.parametrize('email', [
        'david@upm.es',
        'a.b+c-d@sub.example.io',
        'first_last@dominio.com',
        'X@Y.co',
    ])
    def test_valid_emails_pass(self, make_rule, email):
        assert apply(make_rule('email_format'), email) is None

    @pytest.mark.parametrize('bad_email', [
        'sin-arroba',
        'sin-arroba.com',
        '@dom.com',          # missing local part
        'a@dom',             # missing TLD
        'a@@dom.com',
        'a@dom.c',           # TLD too short (regex requires 2+)
    ])
    def test_invalid_emails_fail(self, make_rule, bad_email):
        err = apply(make_rule('email_format'), bad_email)
        assert err and err.error_code == 'EMAIL_FORMAT_FAIL'

# ── url_format ────────────────────────────────────────────────────────────────

class TestUrlFormatRule:
    @pytest.mark.parametrize('url', [
        'https://example.com',
        'http://localhost:8000/api/health',
        'ftp://files.example.com/dir/file.zip',
        'HTTPS://example.com/PATH',
        'https://example.com?query=1&other=2',
    ])
    def test_valid_urls_pass(self, make_rule, url):
        assert apply(make_rule('url_format'), url) is None

    @pytest.mark.parametrize('bad_url', [
        'example.com',
        'htp://malformada.com',
        'just text',
        '://no-scheme.com',
    ])
    def test_invalid_urls_fail(self, make_rule, bad_url):
        err = apply(make_rule('url_format'), bad_url)
        assert err and err.error_code == 'URL_FORMAT_FAIL'

# ── custom message + severity propagation ────────────────────────────────────

class TestRuleMetadata:
    def test_custom_message_overrides_default(self, make_rule):
        rule = make_rule(
            'min_length',
            params={'min': 5},
            custom_message='Demasiado corto, hijo mío.',
        )
        err = apply(rule, 'ab')
        assert err.message == 'Demasiado corto, hijo mío.'

    def test_severity_propagates_from_rule(self, make_rule):
        rule = make_rule('email_format', severity='warning')
        err = apply(rule, 'bad-email')
        assert err.severity == 'warning'

    def test_skip_rules_for_none_value_except_required(self, make_rule):
        # None value short-circuits non-required rules (treated as empty).
        for rule_type in ('min_length', 'max_length', 'regex', 'allowed_values',
                          'email_format', 'url_format',
                          'dni_format', 'nie_format', 'cif_format',
                          'iban_format', 'postal_code_format', 'plate_format'):
            rule = make_rule(rule_type, params={'min': 1, 'max': 1, 'pattern': '.', 'values': ['x']})
            assert apply(rule, None) is None

# ── Spanish-format validators ────────────────────────────────────────────────
# Test values are SYNTHETIC: they pass the algorithm but do not correspond to
# real persons or companies. Real DNIs/CIFs are personal data and must not
# appear in test fixtures.

class TestDNIFormatRule:
    """Spanish DNI: 8 digits + control letter (mod 23 of digits)."""

    @pytest.mark.parametrize('dni', [
        '12345678Z',   # 12345678 % 23 = 14 → 'Z'
        '00000000T',   #        0 % 23 =  0 → 'T'
        '11111111H',   # 11111111 % 23 = 18 → 'H'
        '50000000R',   # 50000000 % 23 =  1 → 'R'
        '99999999R',   # 99999999 % 23 =  1 → 'R'
    ])
    def test_valid_dnis_pass(self, make_rule, dni):
        assert apply(make_rule('dni_format'), dni) is None

    def test_lowercase_letter_is_normalized(self, make_rule):
        # Validator uppercases internally
        assert apply(make_rule('dni_format'), '12345678z') is None

    @pytest.mark.parametrize('bad_dni', [
        '12345678A',   # wrong letter
        '12345678',    # missing letter
        '1234567Z',    # only 7 digits
        '123456789Z',  # 9 digits
        'X1234567L',   # NIE format, not DNI
        '',
        'abcdefghZ',   # non-numeric body
    ])
    def test_invalid_dnis_fail(self, make_rule, bad_dni):
        err = apply(make_rule('dni_format'), bad_dni)
        assert err and err.error_code == 'DNI_FORMAT_FAIL'

class TestNIEFormatRule:
    """Spanish NIE: X/Y/Z prefix + 7 digits + control letter."""

    @pytest.mark.parametrize('nie', [
        'X1234567L',   # body 01234567 % 23 = 19 → 'L'
        'Y0000000Z',   # body 10000000 % 23 = 14 → 'Z'
        'Z9999999H',   # body 29999999 % 23 = 18 → 'H'
    ])
    def test_valid_nies_pass(self, make_rule, nie):
        assert apply(make_rule('nie_format'), nie) is None

    def test_lowercase_normalized(self, make_rule):
        assert apply(make_rule('nie_format'), 'x1234567l') is None

    @pytest.mark.parametrize('bad_nie', [
        'X1234567A',     # wrong checksum letter
        'A1234567L',     # invalid prefix (not X/Y/Z)
        '12345678Z',     # DNI format, not NIE
        'X123456L',      # only 6 digits
        'X12345678L',    # 8 digits
        '',
    ])
    def test_invalid_nies_fail(self, make_rule, bad_nie):
        err = apply(make_rule('nie_format'), bad_nie)
        assert err and err.error_code == 'NIE_FORMAT_FAIL'

class TestCIFFormatRule:
    """Spanish company CIF: org letter + 7 digits + control char.

    Three buckets of organization letter dictate the form of the control:
      - {A,B,E,H}     → control is a digit
      - {P,Q,R,S,N,W} → control is a letter from "JABCDEFGHI"
      - others        → either digit or letter is acceptable
    """

    @pytest.mark.parametrize('cif', [
        'A28015865',    # A = digit-only bucket; body 2801586 → control digit '5'
        'B28015865',    # B = digit-only bucket
        'E28015865',    # E = digit-only bucket
        'H28015865',    # H = digit-only bucket
        'P2801586E',    # P = letter-only bucket; control letter "JABCDEFGHI"[5]='E'
        'Q2801586E',    # Q = letter-only bucket
        'R2801586E',    # R = letter-only bucket
        'S2801586E',    # S = letter-only bucket
        'N2801586E',    # N = letter-only bucket
        'W2801586E',    # W = letter-only bucket
        'C28015865',    # C = either-form: digit also accepted
        'C2801586E',    # C = either-form: letter also accepted
    ])
    def test_valid_cifs_pass(self, make_rule, cif):
        assert apply(make_rule('cif_format'), cif) is None

    def test_lowercase_normalized(self, make_rule):
        assert apply(make_rule('cif_format'), 'a28015865') is None

    @pytest.mark.parametrize('bad_cif', [
        'A28015860',     # digit-only bucket but wrong digit
        'A2801586E',     # digit-only bucket given a letter
        'P28015865',     # letter-only bucket given a digit
        'P2801586X',     # letter-only bucket given a wrong letter
        'I28015865',     # 'I' is not a valid organization letter
        'Ñ28015865',     # 'Ñ' is not a valid organization letter
        '128015865',     # numeric prefix instead of letter
        'A2801586',      # too short
        '',
    ])
    def test_invalid_cifs_fail(self, make_rule, bad_cif):
        err = apply(make_rule('cif_format'), bad_cif)
        assert err and err.error_code == 'CIF_FORMAT_FAIL'

class TestIBANFormatRule:
    """IBAN ISO 13616 — letters→numbers + mod-97 == 1 universal check."""

    @pytest.mark.parametrize('iban', [
        'ES9121000418450200051332',         # standard ES test sample
        'ES91 2100 0418 4502 0005 1332',    # same with formatting spaces
        'GB82WEST12345698765432',           # standard ISO 13616 reference
        'GB82 WEST 1234 5698 7654 32',
        'DE89370400440532013000',           # standard DE test sample
    ])
    def test_valid_ibans_pass(self, make_rule, iban):
        assert apply(make_rule('iban_format'), iban) is None

    def test_lowercase_normalized(self, make_rule):
        assert apply(make_rule('iban_format'), 'es9121000418450200051332') is None

    @pytest.mark.parametrize('bad_iban', [
        'ES9121000418450200051333',  # last digit changed → mod-97 fails
        'XX0000000000000000',        # invalid country + invalid checksum
        '12ES2100041845',            # digits where letters expected
        'ES',                        # too short
        '',
        'ES91-2100-0418-45',         # contains hyphens (only alphanumeric allowed)
    ])
    def test_invalid_ibans_fail(self, make_rule, bad_iban):
        err = apply(make_rule('iban_format'), bad_iban)
        assert err and err.error_code == 'IBAN_FORMAT_FAIL'

class TestPostalCodeFormatRule:
    """Spanish postal code: 5 digits, first 2 form province (01-52)."""

    @pytest.mark.parametrize('cp', [
        '28001',   # Madrid
        '08001',   # Barcelona
        '01001',   # Álava (first province)
        '52001',   # Melilla
        '51001',   # Ceuta
        '46001',   # Valencia
    ])
    def test_valid_postal_codes_pass(self, make_rule, cp):
        assert apply(make_rule('postal_code_format'), cp) is None

    @pytest.mark.parametrize('bad_cp', [
        '53001',     # province 53 doesn't exist
        '00001',     # province 00 invalid
        '99999',     # province 99 invalid
        '0123',      # only 4 digits
        '012345',    # 6 digits
        '28A01',     # contains a letter
        '',
    ])
    def test_invalid_postal_codes_fail(self, make_rule, bad_cp):
        err = apply(make_rule('postal_code_format'), bad_cp)
        assert err and err.error_code == 'POSTAL_CODE_FORMAT_FAIL'

class TestPlateFormatRule:
    """Spanish license plate (post-2000): 4 digits + 3 valid consonants."""

    @pytest.mark.parametrize('plate', [
        '1234 BCD',      # with whitespace
        '1234BCD',       # without whitespace
        '0000BCD',       # leading zeros
        '9999ZZZ',       # max digits, all-Z
        '4321 BCDF'[:8], # exact length
    ])
    def test_valid_plates_pass(self, make_rule, plate):
        assert apply(make_rule('plate_format'), plate) is None

    def test_lowercase_normalized(self, make_rule):
        assert apply(make_rule('plate_format'), '1234 bcd') is None

    @pytest.mark.parametrize('bad_plate', [
        '1234 ABC',     # 'A' is a vowel (forbidden)
        '1234 BCE',     # 'E' is a vowel
        '1234 BCQ',     # 'Q' is forbidden
        '1234 BCI',     # 'I' is a vowel
        '123 BCD',      # only 3 digits
        '12345 BCD',    # 5 digits
        '1234 BC',      # only 2 letters
        '1234 BCDE',    # 4 letters
        'M 1234 AB',    # pre-2000 format (province prefix)
        '',
    ])
    def test_invalid_plates_fail(self, make_rule, bad_plate):
        err = apply(make_rule('plate_format'), bad_plate)
        assert err and err.error_code == 'PLATE_FORMAT_FAIL'

class TestTimeIntervalRule:
    """ """

    # Helper: build a "Monday 08:00–18:00" weekday rule.
    @pytest.fixture
    def workday_rule(self, make_rule):
        return make_rule('time_interval', params={
            'weekdays': [0, 1, 2, 3, 4],   # Mon..Fri
            'time_from': '08:00',
            'time_to':   '18:00',
            'allow_overnight': False,
        })

    def test_datetime_within_workday_passes(self, workday_rule):
        # 2026-05-04 was a Monday
        assert apply(workday_rule, datetime(2026, 5, 4, 9, 30)) is None

    def test_datetime_after_hours_fails(self, workday_rule):
        err = apply(workday_rule, datetime(2026, 5, 4, 22, 0))
        assert err and err.error_code == 'TIME_INTERVAL_FAIL'

    def test_datetime_on_weekend_fails(self, workday_rule):
        # 2026-05-09 is a Saturday
        err = apply(workday_rule, datetime(2026, 5, 9, 10, 0))
        assert err and err.error_code == 'TIME_INTERVAL_FAIL'

    def test_time_only_within_window(self, workday_rule):
        # No weekday context → only the time bound is checked
        assert apply(workday_rule, dt_time(12, 0)) is None
        err = apply(workday_rule, dt_time(7, 30))
        assert err and err.error_code == 'TIME_INTERVAL_FAIL'

    def test_overnight_interval(self, make_rule):
        rule = make_rule('time_interval', params={
            'time_from': '22:00', 'time_to': '06:00', 'allow_overnight': True,
        })
        # Inside the cross-midnight window
        assert apply(rule, dt_time(23, 30)) is None
        assert apply(rule, dt_time(2, 0))  is None
        # Outside the window
        err = apply(rule, dt_time(15, 0))
        assert err and err.error_code == 'TIME_INTERVAL_FAIL'

    def test_only_weekday_constraint(self, make_rule):
        rule = make_rule('time_interval', params={'weekdays': [5, 6]})  # weekends only
        assert apply(rule, datetime(2026, 5, 9, 10, 0))  is None    # Saturday
        err = apply(rule, datetime(2026, 5, 4, 10, 0))               # Monday
        assert err and err.error_code == 'TIME_INTERVAL_FAIL'

    def test_only_time_from(self, make_rule):
        rule = make_rule('time_interval', params={'time_from': '09:00'})
        assert apply(rule, dt_time(10, 0)) is None
        err = apply(rule, dt_time(8, 30))
        assert err and err.error_code == 'TIME_INTERVAL_FAIL'

    def test_empty_params_is_permissive(self, make_rule):
        rule = make_rule('time_interval', params={})
        assert apply(rule, datetime(2026, 5, 9, 23, 59)) is None
        assert apply(rule, dt_time(0, 0))                is None

    def test_non_temporal_value_is_skipped(self, make_rule, workday_rule):
        # If the field type does not produce a datetime/time, the rule must
        # not flag the row — the validator simply does not apply.
        assert apply(workday_rule, 'arbitrary string') is None
        assert apply(workday_rule, 42)                  is None

class TestStatisticalOutlierRule:
    """
    work happens in ValidationService.validate); these tests cover the helper
    primitives that drive that 2-pass logic.
"""

    def test_zscore_flags_extreme_value(self):
        from ingestion_engine.services.validation_service import (
            _compute_outlier_stats, _is_outlier,
        )
        normal_sample = [10.0, 11.0, 9.5, 10.5, 10.2, 9.8] * 5
        stats = _compute_outlier_stats(normal_sample, 'zscore')
        assert stats is not None
        assert _is_outlier(50.0, 'zscore', threshold=3.0, stats=stats) is True
        assert _is_outlier(10.1, 'zscore', threshold=3.0, stats=stats) is False

    def test_iqr_flags_outside_fences(self):
        from ingestion_engine.services.validation_service import (
            _compute_outlier_stats, _is_outlier,
        )
        sample = [1, 2, 3, 4, 5, 6, 7, 8, 9, 10]
        stats = _compute_outlier_stats(sample, 'iqr')
        assert stats is not None
        # Standard k=1.5 IQR fences should flag a value far below Q1 - 1.5*IQR
        assert _is_outlier(-50, 'iqr', threshold=1.5, stats=stats) is True
        assert _is_outlier(5,   'iqr', threshold=1.5, stats=stats) is False

    def test_pct_deviation_flags_large_drift(self):
        from ingestion_engine.services.validation_service import (
            _compute_outlier_stats, _is_outlier,
        )
        sample = [100.0] * 20
        stats = _compute_outlier_stats(sample, 'pct_deviation')
        # Any deviation from the mean → infinite percent change above zero,
        # so 150 vs mean=100 is 50% off → exceeds threshold=20.
        assert _is_outlier(150, 'pct_deviation', threshold=20, stats=stats) is True
        assert _is_outlier(105, 'pct_deviation', threshold=20, stats=stats) is False

    def test_constant_series_yields_no_outlier(self):
        from ingestion_engine.services.validation_service import (
            _compute_outlier_stats, _is_outlier,
        )
        stats = _compute_outlier_stats([5.0] * 10, 'zscore')
        assert stats is not None
        # Standard deviation = 0 → cannot detect outliers; method must not crash.
        assert _is_outlier(999, 'zscore', threshold=3.0, stats=stats) is False

    def test_small_sample_returns_none_for_zscore(self):
        from ingestion_engine.services.validation_service import _compute_outlier_stats
        assert _compute_outlier_stats([1.0],     'zscore') is None
        assert _compute_outlier_stats([1.0, 2.0],'zscore') is not None

    def test_small_sample_returns_none_for_iqr(self):
        from ingestion_engine.services.validation_service import _compute_outlier_stats
        assert _compute_outlier_stats([1, 2, 3],       'iqr') is None
        assert _compute_outlier_stats([1, 2, 3, 4, 5], 'iqr') is not None

    def test_to_numeric_for_stats_handles_temporal_types(self):
        from ingestion_engine.services.validation_service import _to_numeric_for_stats
        # time → seconds since midnight
        assert _to_numeric_for_stats(dt_time(1, 0, 0)) == 3600
        # datetime → POSIX timestamp (just check it's numeric)
        ts = _to_numeric_for_stats(datetime(2026, 1, 1, 12, 0))
        assert isinstance(ts, float) and ts > 0
        # bool excluded so it doesn't sneak in as 0/1
        assert _to_numeric_for_stats(True) is None
        # plain numbers
        assert _to_numeric_for_stats(42)   == 42.0
        assert _to_numeric_for_stats(3.14) == 3.14
        # other types
        assert _to_numeric_for_stats('x')  is None

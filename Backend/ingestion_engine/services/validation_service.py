"""
ValidationService
─────────────────
Validates every row of a mapped DataFrame against TemplateField definitions
and their associated FieldValidationRule records.

Checks per row (in order):
  1. Required fields are non-empty              → REQUIRED_MISSING
  2. Values coerce to the declared field_type   → TYPE_MISMATCH
  2b. Geo range check for latitude/longitude    → GEO_RANGE_FAIL
  3. Legacy regex validation_rule (on field)    → REGEX_FAIL
  4. FieldValidationRule pre-import rules       → (see rule types below)
  5. Duplicate detection within the batch       → DUPLICATE

Pre-import FieldValidationRule codes:
  MIN_LENGTH_FAIL      — text shorter than params["min"]
  MAX_LENGTH_FAIL      — text longer than params["max"]
  MIN_VALUE_FAIL       — number/date/time below params["min"]
  MAX_VALUE_FAIL       — number/date/time above params["max"]
  REGEX_FAIL           — doesn't match params["pattern"]
  ALLOWED_VALUES_FAIL  — value not in params["values"]
  UNIQUE_BATCH_FAIL    — duplicate value in this import batch (field-level)
  EMAIL_FORMAT_FAIL    — value is not a valid email address
  URL_FORMAT_FAIL      — value is not a valid URL
  GEO_RANGE_FAIL       — latitude/longitude outside valid geographic range
  DNI_FORMAT_FAIL      — value is not a valid Spanish DNI
  NIE_FORMAT_FAIL      — value is not a valid Spanish NIE
  CIF_FORMAT_FAIL      — value is not a valid Spanish CIF
  IBAN_FORMAT_FAIL     — value fails ISO 13616 mod-97 check
  POSTAL_CODE_FORMAT_FAIL — value is not a valid Spanish postal code (5 digits, province 01-52)
  PLATE_FORMAT_FAIL    — value is not a valid Spanish license plate (post-2000 format)
  TIME_INTERVAL_FAIL   — date/datetime/time value falls outside the allowed weekday/time window
  STATISTICAL_OUTLIER  — numeric/temporal value is statistically anomalous within the import batch
  CROSS_COLUMN_FAIL    — comparison between two coerced columns of the same row failed
  CONDITIONAL_FAIL     — implication "if condition then assertion" violated for a row

Returns a ValidationResult entity (no DB writes).
All error messages are in Spanish.
"""
import re
import logging
import operator
import statistics
from collections import defaultdict
from datetime import datetime, time as dt_time
from typing import Optional

import pandas as pd

from ..domain.entities import ValidationResult, ValidationSummary, RowError

logger = logging.getLogger(__name__)

# ── Date formats tried (in order) ────────────────────────────────────────────
_DATE_FORMATS = (
    '%d/%m/%Y', '%Y-%m-%d', '%m/%d/%Y', '%Y%m%d', '%d-%m-%Y',
    '%d/%m/%Y %H:%M:%S', '%Y-%m-%d %H:%M:%S', '%d-%m-%Y %H:%M:%S',
)
_DATE_FORMATS_HUMAN = 'DD/MM/AAAA, AAAA-MM-DD, AAAA-MM-DD HH:MM:SS'

# ── Time formats tried (in order) ────────────────────────────────────────────
_TIME_FORMATS = ('%H:%M:%S', '%H:%M', '%I:%M:%S %p', '%I:%M %p')
_TIME_FORMATS_HUMAN = 'HH:MM:SS, HH:MM'

# ── Email / URL patterns ──────────────────────────────────────────────────────
_EMAIL_RE = re.compile(r'^[a-zA-Z0-9._%+\-]+@[a-zA-Z0-9.\-]+\.[a-zA-Z]{2,}$')
_URL_RE   = re.compile(r'^(https?|ftp)://[^\s/$.?#].[^\s]*$', re.IGNORECASE)

# ── Spanish-format validators ────────────────────────────────────────────────
# DNI / NIE control letter table (mod 23 of the numeric body).
_DNI_LETTERS = "TRWAGMYFPDXBNJZSQVHLCKE"

# Allowed plate letters (post-2000 Spanish format): no vowels, no Ñ, no Q.
_PLATE_LETTERS = "BCDFGHJKLMNPRSTVWXYZ"

_DNI_RE       = re.compile(r'^\d{8}[A-Z]$')
_NIE_RE       = re.compile(r'^[XYZ]\d{7}[A-Z]$')
_CIF_RE       = re.compile(r'^[ABCDEFGHJKLMNPQRSUVW]\d{7}[0-9A-J]$')
_POSTAL_ES_RE = re.compile(r'^\d{5}$')
_PLATE_ES_RE  = re.compile(rf'^\d{{4}}\s?[{_PLATE_LETTERS}]{{3}}$')

# CIF organization-letter buckets — they constrain the form of the control char.
_CIF_LETTER_ONLY = set('PQRSNW')   # control must be a letter from "JABCDEFGHI"
_CIF_DIGIT_ONLY  = set('ABEH')     # control must be a digit
# Other letters (CDFGJUV) accept either form.

# NIE prefix → numeric mapping for mod-23 reuse.
_NIE_PREFIX_MAP = {'X': '0', 'Y': '1', 'Z': '2'}

def _check_dni(s: str) -> bool:
    """Validate Spanish DNI: 8 digits + control letter computed via mod 23."""
    s = s.strip().upper()
    if not _DNI_RE.match(s):
        return False
    return s[8] == _DNI_LETTERS[int(s[:8]) % 23]

def _check_nie(s: str) -> bool:
    """Validate Spanish NIE: prefix X/Y/Z + 7 digits + control letter.

    Algorithm: replace prefix (X→0, Y→1, Z→2) and apply DNI's mod-23 check
    on the resulting 8-digit number.
    """
    s = s.strip().upper()
    if not _NIE_RE.match(s):
        return False
    body = _NIE_PREFIX_MAP[s[0]] + s[1:8]
    return s[8] == _DNI_LETTERS[int(body) % 23]

def _check_cif(s: str) -> bool:
    """Validate Spanish CIF (company tax ID).

    Format: organisation-letter (1) + body digits (7) + control char (1).
    The control depends on the organisation letter:
      - {P, Q, R, S, N, W}      → must be the letter "JABCDEFGHI"[d]
      - {A, B, E, H}            → must be the digit d
      - {C, D, F, G, J, U, V}   → either form is acceptable
    where d = (10 - sum_total mod 10) mod 10, and sum_total combines:
      - even-position digits (1-based: 2, 4, 6) added straight,
      - odd-position digits (1, 3, 5, 7) doubled and cross-summed.
    """
    s = s.strip().upper()
    if not _CIF_RE.match(s):
        return False
    initial = s[0]
    body = s[1:8]
    control = s[8]

    # Even positions (1-based 2,4,6 → indices 1,3,5)
    sum_even = sum(int(d) for d in body[1::2])

    # Odd positions (1-based 1,3,5,7 → indices 0,2,4,6) doubled and cross-summed
    sum_odd = 0
    for d in body[0::2]:
        doubled = int(d) * 2
        sum_odd += doubled // 10 + doubled % 10

    d_val = (10 - (sum_even + sum_odd) % 10) % 10
    expected_letter = "JABCDEFGHI"[d_val]
    expected_digit = str(d_val)

    if initial in _CIF_LETTER_ONLY:
        return control == expected_letter
    if initial in _CIF_DIGIT_ONLY:
        return control == expected_digit
    return control in (expected_letter, expected_digit)

def _check_iban(s: str) -> bool:
    """Validate IBAN via ISO 13616 (mod-97 = 1).

    1. Strip whitespace, uppercase.
    2. Sanity check: 4..34 alphanumeric chars; 2 letters then 2 digits at start.
    3. Move the first 4 chars to the end.
    4. Substitute each letter with its numeric value (A=10, B=11, ..., Z=35).
    5. Treat the resulting string as a big integer; valid iff mod 97 == 1.
    """
    s = s.strip().upper().replace(' ', '')
    if not (4 <= len(s) <= 34):
        return False
    if not (s[:2].isalpha() and s[2:4].isdigit() and s.isalnum()):
        return False
    rearranged = s[4:] + s[:4]
    parts = []
    for ch in rearranged:
        if ch.isdigit():
            parts.append(ch)
        else:
            parts.append(str(ord(ch) - ord('A') + 10))
    return int(''.join(parts)) % 97 == 1

def _check_postal_es(s: str) -> bool:
    """Validate Spanish postal code: 5 digits with first 2 = province (01-52)."""
    s = s.strip()
    if not _POSTAL_ES_RE.match(s):
        return False
    province = int(s[:2])
    return 1 <= province <= 52

def _check_plate_es(s: str) -> bool:
    """Validate Spanish license plate (post-2000 format): NNNN LLL.

    Allowed letters exclude vowels (A, E, I, O, U) and Ñ, Q.
    Whitespace between the 4 digits and 3 letters is optional.
    """
    s = s.strip().upper()
    return bool(_PLATE_ES_RE.match(s))

def _check_time_interval(value, params: dict) -> bool:
    """
    Check whether a temporal value falls inside an allowed weekday/time window.

    Accepts coerced values of type ``datetime`` (date/datetime fields) or
    ``datetime.time`` (time fields). For other types returns True (rule not
    applicable).

    params keys (all optional):
      - weekdays:        list of ints 0-6 (Mon=0..Sun=6). Empty list = any day.
      - time_from:       "HH:MM[:SS]" lower bound. Empty = no lower bound.
      - time_to:         "HH:MM[:SS]" upper bound. Empty = no upper bound.
      - allow_overnight: when True and time_from > time_to, the interval is
                         interpreted as crossing midnight (e.g., 22:00..06:00
                         matches values >= 22:00 OR <= 06:00).
    """
    weekdays = params.get('weekdays') or []
    time_from_s = params.get('time_from') or ''
    time_to_s = params.get('time_to') or ''
    allow_overnight = bool(params.get('allow_overnight', False))

    if isinstance(value, datetime):
        weekday, time_part = value.weekday(), value.time()
    elif isinstance(value, dt_time):
        weekday, time_part = None, value
    else:
        return True

    if weekdays and weekday is not None and weekday not in weekdays:
        return False

    if time_part is not None and (time_from_s or time_to_s):
        try:
            tf = _parse_time(time_from_s) if time_from_s else None
            tt = _parse_time(time_to_s) if time_to_s else None
        except ValueError:
            return True  # malformed params → skip the check (don't block the row)

        if tf and tt:
            if allow_overnight and tf > tt:
                if not (time_part >= tf or time_part <= tt):
                    return False
            else:
                if not (tf <= time_part <= tt):
                    return False
        elif tf and time_part < tf:
            return False
        elif tt and time_part > tt:
            return False

    return True

# Outlier detection requires a 2-pass approach (precompute stats over the full
# batch, then evaluate each row). The precomputation lives in
# `ValidationService.validate()`; helpers below are pure.

def _to_numeric_for_stats(value) -> Optional[float]:
    """Project a coerced value onto the real line for statistical comparison.

    - int / float (excluding bool) → as-is
    - datetime → POSIX timestamp (seconds)
    - time     → seconds since midnight
    Other types → None (excluded from stats).
    """
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return float(value)
    if isinstance(value, datetime):
        return value.timestamp()
    if isinstance(value, dt_time):
        return value.hour * 3600 + value.minute * 60 + value.second
    return None

def _compute_outlier_stats(values: list, method: str) -> Optional[dict]:
    """Precompute the statistics needed by `_is_outlier`. Returns None if the
    sample is too small to produce a meaningful result for the given method."""
    if not values:
        return None
    if method == 'zscore':
        if len(values) < 2:
            return None
        return {'mean': statistics.fmean(values), 'std': statistics.pstdev(values)}
    if method == 'iqr':
        if len(values) < 4:
            return None
        q1, _, q3 = statistics.quantiles(values, n=4)
        return {'q1': q1, 'q3': q3, 'iqr': q3 - q1}
    if method == 'pct_deviation':
        return {'mean': statistics.fmean(values)}
    return None

def _is_outlier(value: float, method: str, threshold: float, stats: dict) -> bool:
    """Return True iff ``value`` is an outlier given ``stats`` precomputed by
    ``_compute_outlier_stats`` for the same ``method``."""
    if method == 'zscore':
        std = stats.get('std', 0)
        if std == 0:
            return False  # constant series → no outliers
        return abs(value - stats['mean']) / std > threshold
    if method == 'iqr':
        lower = stats['q1'] - threshold * stats['iqr']
        upper = stats['q3'] + threshold * stats['iqr']
        return value < lower or value > upper
    if method == 'pct_deviation':
        mean = stats['mean']
        if mean == 0:
            return False
        return abs(value - mean) / abs(mean) * 100 > threshold
    return False

_OPERATORS = {
    'lt':  operator.lt,
    'lte': operator.le,
    'gt':  operator.gt,
    'gte': operator.ge,
    'eq':  operator.eq,
    'neq': operator.ne,
}
_OP_SYMBOL = {'lt': '<', 'lte': '≤', 'gt': '>', 'gte': '≥', 'eq': '=', 'neq': '≠'}

def _check_cross_column(a, op_key: str, b) -> bool:
    """
    Apply a comparison operator between two already-coerced values.

    Returns True iff the comparison holds. On unknown operator or incompatible
    types (TypeError from <, > between mixed kinds), returns True so the rule
    is silently ignored — same conservative behaviour as min_value/max_value.
    Callers must skip evaluation when either side is None.
    """
    fn = _OPERATORS.get(op_key)
    if fn is None:
        return True
    try:
        return fn(a, b)
    except TypeError:
        return True

def _coerce_condition_value(raw, field_type: str):
    """
    Convert the string-stored condition_value into the field's coerced type.
    Returns None on failure (caller treats as malformed → rule skipped).
    """
    if raw is None or raw == '':
        return None
    coercer = TYPE_COERCERS.get(field_type)
    if coercer is None:
        return raw
    try:
        return coercer(raw)
    except (ValueError, TypeError):
        return None

def _evaluate_condition(value, op_key: str, raw_threshold, field_type: str) -> bool:
    """
    Trigger predicate: does the antecedent hold for this row?

    Returns True iff the assertion must be checked. Empty / malformed
    inputs cause the rule to be silently skipped (returns False).
    """
    if op_key == 'is_empty':
        return value is None
    if op_key == 'is_not_empty':
        return value is not None
    if value is None:
        return False
    threshold = _coerce_condition_value(raw_threshold, field_type)
    if threshold is None:
        return False
    fn = _OPERATORS.get(op_key)
    if fn is None:
        return False
    try:
        return fn(value, threshold)
    except TypeError:
        return False

def _check_assertion(target_value, assertion: str, params: dict, field_type: str) -> bool:
    """True iff the assertion holds. False means the rule should fire an error."""
    if assertion == 'required':
        return target_value is not None
    if assertion == 'must_be_empty':
        return target_value is None
    if target_value is None:
        return False
    if assertion == 'min_value':
        m = _coerce_condition_value(params.get('min'), field_type) if params.get('min') is not None else None
        if m is None:
            return True   # malformed → skip
        try:
            return target_value >= m
        except TypeError:
            return True
    if assertion == 'max_value':
        m = _coerce_condition_value(params.get('max'), field_type) if params.get('max') is not None else None
        if m is None:
            return True
        try:
            return target_value <= m
        except TypeError:
            return True
    if assertion == 'allowed_values':
        allowed = params.get('values') or []
        if not allowed:
            return True
        return str(target_value) in [str(v) for v in allowed]
    return True   # unknown assertion → no-op

def _build_conditional_msg(cr, cond_val, target_val) -> str:
    """Spanish-human message describing a CONDITIONAL_FAIL violation."""
    cond_op = dict(
        eq='=', neq='≠', lt='<', lte='≤', gt='>', gte='≥',
        is_empty='está vacío', is_not_empty='tiene valor',
    ).get(cr.condition_operator, cr.condition_operator)
    assertion_label = dict(
        required="es obligatorio",
        must_be_empty="debe estar vacío",
        min_value=f"debe ser ≥ {(cr.target_params or {}).get('min', '?')}",
        max_value=f"debe ser ≤ {(cr.target_params or {}).get('max', '?')}",
        allowed_values=f"debe estar en la lista permitida",
    ).get(cr.target_assertion, cr.target_assertion)

    name_c = cr.condition_field.destination_field
    name_t = cr.target_field.destination_field
    if cr.condition_operator in ('is_empty', 'is_not_empty'):
        cond_desc = f"{name_c} {cond_op}"
    else:
        cond_desc = f"{name_c} {cond_op} {cr.condition_value!r}"
    return (
        f"Regla condicional violada: cuando {cond_desc}, "
        f"{name_t} {assertion_label} (valor actual: {target_val!r})."
    )

def _parse_date(value):
    raw = str(value).strip()
    for fmt in _DATE_FORMATS:
        try:
            return datetime.strptime(raw, fmt)
        except ValueError:
            continue
    raise ValueError(raw)

def _parse_time(value):
    raw = str(value).strip()
    for fmt in _TIME_FORMATS:
        try:
            return datetime.strptime(raw, fmt).time()
        except ValueError:
            continue
    raise ValueError(raw)

def _coerce_latitude(value):
    return float(str(value).replace(',', '.').replace(' ', ''))

def _coerce_longitude(value):
    return float(str(value).replace(',', '.').replace(' ', ''))

# ── Type coercers ─────────────────────────────────────────────────────────────
TYPE_COERCERS = {
    'string':    lambda v: str(v).strip(),
    'integer':   lambda v: int(float(str(v).replace(',', '.').replace(' ', ''))),
    'decimal':   lambda v: float(str(v).replace(',', '.').replace(' ', '')),
    'date':      _parse_date,
    'datetime':  _parse_date,
    'boolean':   lambda v: str(v).strip().lower() in ('true', '1', 'yes', 'si', 'sí', 'y'),
    'time':      _parse_time,
    'latitude':  _coerce_latitude,
    'longitude': _coerce_longitude,
}

# ── Descriptive type-error hints (Spanish) ───────────────────────────────────
_TYPE_ERROR_HINTS = {
    'integer':   "no es un número entero válido. Ejemplo válido: 42",
    'decimal':   "no es un número decimal válido. Usa punto o coma como separador. Ejemplo: 3,14",
    'date':      f"no tiene un formato de fecha reconocido. Formatos aceptados: {_DATE_FORMATS_HUMAN}",
    'datetime':  f"no tiene un formato de fecha/hora reconocido. Formatos aceptados: {_DATE_FORMATS_HUMAN}",
    'boolean':   "no es un valor booleano válido. Valores aceptados: true/false, 1/0, sí/no, y/n",
    'time':      f"no tiene un formato de hora reconocido. Formatos aceptados: {_TIME_FORMATS_HUMAN}",
    'latitude':  "no es una latitud válida. El valor debe ser un número entre -90 y 90.",
    'longitude': "no es una longitud válida. El valor debe ser un número entre -180 y 180.",
}

def _build_type_error_message(raw: str, field_type: str) -> str:
    """Returns a human-readable TYPE_MISMATCH message in Spanish."""
    hint = _TYPE_ERROR_HINTS.get(field_type)
    if hint:
        return f"'{raw}' {hint}."
    return f"'{raw}' no se puede convertir al tipo '{field_type}'."

def _apply_rule(rule, coerced_value, raw_str: str, row_num: int, dest_field: str) -> Optional[RowError]:
    """
    Apply a single FieldValidationRule (pre-import phase) to a coerced value.
    Returns a RowError if the rule is violated, otherwise None.
    """
    params = rule.params or {}
    severity = rule.severity

    def _make_error(code, default_msg):
        msg = rule.custom_message or default_msg
        return RowError(
            row_number=row_num,
            column_name=dest_field,
            raw_value=raw_str[:200],
            error_code=code,
            message=msg,
            severity=severity,
        )

    # ── required ──────────────────────────────────────────────────────────────
    if rule.rule_type == 'required':
        # This is also handled at the TemplateField.is_required level,
        # but a FieldValidationRule of type 'required' enforces the same check
        # with a custom message and configurable severity.
        is_empty = coerced_value is None or coerced_value == ''
        if is_empty:
            return _make_error(
                'REQUIRED_MISSING',
                f"El campo '{dest_field}' es obligatorio pero está vacío.",
            )
        return None

    # Skip rules for empty values (required check above handles emptiness)
    if coerced_value is None:
        return None

    val_str = str(coerced_value)

    # ── min_length ────────────────────────────────────────────────────────────
    if rule.rule_type == 'min_length':
        min_len = int(params.get('min', 0))
        if len(val_str) < min_len:
            return _make_error(
                'MIN_LENGTH_FAIL',
                f"El campo '{dest_field}' tiene {len(val_str)} caracteres "
                f"pero se requieren al menos {min_len}.",
            )

    # ── max_length ────────────────────────────────────────────────────────────
    elif rule.rule_type == 'max_length':
        max_len = int(params.get('max', 0))
        if len(val_str) > max_len:
            return _make_error(
                'MAX_LENGTH_FAIL',
                f"El campo '{dest_field}' tiene {len(val_str)} caracteres "
                f"pero el máximo permitido es {max_len}.",
            )

    # ── min_value ─────────────────────────────────────────────────────────────
    elif rule.rule_type == 'min_value':
        min_val = params.get('min')
        try:
            if isinstance(coerced_value, datetime):
                min_dt = _parse_date(str(min_val))
                if coerced_value < min_dt:
                    return _make_error(
                        'MIN_VALUE_FAIL',
                        f"'{val_str}' es anterior a la fecha mínima permitida ({min_val}).",
                    )
            elif isinstance(coerced_value, dt_time):
                min_t = _parse_time(str(min_val))
                if coerced_value < min_t:
                    return _make_error(
                        'MIN_VALUE_FAIL',
                        f"'{val_str}' es anterior a la hora mínima permitida ({min_val}).",
                    )
            else:
                if float(coerced_value) < float(min_val):
                    return _make_error(
                        'MIN_VALUE_FAIL',
                        f"'{val_str}' es menor que el valor mínimo permitido ({min_val}).",
                    )
        except (TypeError, ValueError):
            pass

    # ── max_value ─────────────────────────────────────────────────────────────
    elif rule.rule_type == 'max_value':
        max_val = params.get('max')
        try:
            if isinstance(coerced_value, datetime):
                max_dt = _parse_date(str(max_val))
                if coerced_value > max_dt:
                    return _make_error(
                        'MAX_VALUE_FAIL',
                        f"'{val_str}' es posterior a la fecha máxima permitida ({max_val}).",
                    )
            elif isinstance(coerced_value, dt_time):
                max_t = _parse_time(str(max_val))
                if coerced_value > max_t:
                    return _make_error(
                        'MAX_VALUE_FAIL',
                        f"'{val_str}' es posterior a la hora máxima permitida ({max_val}).",
                    )
            else:
                if float(coerced_value) > float(max_val):
                    return _make_error(
                        'MAX_VALUE_FAIL',
                        f"'{val_str}' supera el valor máximo permitido ({max_val}).",
                    )
        except (TypeError, ValueError):
            pass

    # ── regex ─────────────────────────────────────────────────────────────────
    elif rule.rule_type == 'regex':
        pattern = params.get('pattern', '')
        try:
            if pattern and not re.match(pattern, val_str):
                return _make_error(
                    'REGEX_FAIL',
                    f"'{val_str}' no cumple el patrón de validación '{pattern}'.",
                )
        except re.error as rex:
            logger.warning(f"Regex inválido en FieldValidationRule pk={rule.pk}: {rex}")
            return _make_error(
                'INVALID_RULE',
                f"La expresión regular '{pattern}' tiene un error de sintaxis.",
            )

    # ── allowed_values ────────────────────────────────────────────────────────
    elif rule.rule_type == 'allowed_values':
        allowed = params.get('values', [])
        if allowed and val_str not in [str(v) for v in allowed]:
            return _make_error(
                'ALLOWED_VALUES_FAIL',
                f"'{val_str}' no es un valor permitido. "
                f"Valores aceptados: {', '.join(str(v) for v in allowed)}.",
            )

    # ── email_format ──────────────────────────────────────────────────────────
    elif rule.rule_type == 'email_format':
        if not _EMAIL_RE.match(val_str):
            return _make_error(
                'EMAIL_FORMAT_FAIL',
                f"'{val_str}' no es una dirección de email válida.",
            )

    # ── url_format ────────────────────────────────────────────────────────────
    elif rule.rule_type == 'url_format':
        if not _URL_RE.match(val_str):
            return _make_error(
                'URL_FORMAT_FAIL',
                f"'{val_str}' no es una URL válida. "
                "Debe comenzar con http://, https:// o ftp://",
            )

    # ── dni_format (España) ───────────────────────────────────────────────────
    elif rule.rule_type == 'dni_format':
        if not _check_dni(val_str):
            return _make_error(
                'DNI_FORMAT_FAIL',
                f"'{val_str}' no es un DNI válido. "
                "Formato esperado: 8 dígitos + letra de control.",
            )

    # ── nie_format (España) ───────────────────────────────────────────────────
    elif rule.rule_type == 'nie_format':
        if not _check_nie(val_str):
            return _make_error(
                'NIE_FORMAT_FAIL',
                f"'{val_str}' no es un NIE válido. "
                "Formato esperado: X, Y o Z + 7 dígitos + letra de control.",
            )

    # ── cif_format (España) ───────────────────────────────────────────────────
    elif rule.rule_type == 'cif_format':
        if not _check_cif(val_str):
            return _make_error(
                'CIF_FORMAT_FAIL',
                f"'{val_str}' no es un CIF válido. "
                "Formato esperado: letra de organización + 7 dígitos + dígito o letra de control.",
            )

    # ── iban_format ───────────────────────────────────────────────────────────
    elif rule.rule_type == 'iban_format':
        if not _check_iban(val_str):
            return _make_error(
                'IBAN_FORMAT_FAIL',
                f"'{val_str}' no es un IBAN válido. "
                "Comprueba el código de país, los dígitos de control y la longitud.",
            )

    # ── postal_code_format (España) ───────────────────────────────────────────
    elif rule.rule_type == 'postal_code_format':
        if not _check_postal_es(val_str):
            return _make_error(
                'POSTAL_CODE_FORMAT_FAIL',
                f"'{val_str}' no es un código postal español válido. "
                "Debe tener 5 dígitos y empezar con un código de provincia (01-52).",
            )

    # ── plate_format (España) ─────────────────────────────────────────────────
    elif rule.rule_type == 'plate_format':
        if not _check_plate_es(val_str):
            return _make_error(
                'PLATE_FORMAT_FAIL',
                f"'{val_str}' no es una matrícula española válida. "
                "Formato esperado: 4 dígitos + 3 letras consonantes (sin vocales, Ñ ni Q).",
            )

    elif rule.rule_type == 'time_interval':
        if isinstance(coerced_value, (datetime, dt_time)):
            if not _check_time_interval(coerced_value, params):
                return _make_error(
                    'TIME_INTERVAL_FAIL',
                    f"'{val_str}' está fuera del intervalo permitido "
                    "(día de la semana u hora no autorizados).",
                )

    # statistical_outlier is handled in ValidationService.validate() (2-pass)
    # because it requires statistics precomputed over the full batch.

    return None

class ValidationService:
    """
    Pure validation — no database writes.
    All TemplateField objects must already be fetched by the caller.
    FieldValidationRule objects are prefetched via related_name='validation_rules'.
    """

    def validate(self,
                 df: pd.DataFrame,
                 fields: list,
                 duplicate_key_fields: Optional[list] = None,
                 cross_column_rules: Optional[list] = None,
                 conditional_rules: Optional[list] = None) -> ValidationResult:
        """
        Args:
            df:                   Mapped DataFrame (columns = destination field names).
            fields:               List of TemplateField instances (with validation_rules prefetched).
            duplicate_key_fields: Field names that together define row uniqueness (batch-level).
            cross_column_rules:   Optional list of CrossColumnRule (or duck-typed) instances.
            conditional_rules:    Optional list of ConditionalRule (or duck-typed) instances.
                                  Evaluated per row after cross-column rules; assertion only
                                  runs when the antecedent condition holds.
        """
        errors: list = []
        valid_rows: list = []
        duplicate_count = 0
        seen_keys: set = set()

        # Track unique_batch rule per field: {dest_field: set_of_seen_values}
        unique_batch_seen: dict = defaultdict(set)

        field_map = {f.destination_field: f for f in fields}

        # ── Pass 0: precompute statistics for `statistical_outlier` rules ─────
        # Outlier detection needs to know the distribution of the whole batch
        # before it can flag individual rows, so we walk the relevant columns
        # once up-front. Failures here (e.g. <2 numeric values) silently disable
        # the rule for that field — better than blocking the import.
        outlier_specs = self._precompute_outlier_specs(df, fields)

        for row_idx, row in df.iterrows():
            row_num = int(row_idx) + 2   # 1-based, +1 for header row
            row_dict = row.to_dict()
            row_errors: list = []
            coerced: dict = {}

            for dest_field, tf in field_map.items():
                raw = row_dict.get(dest_field, '')
                is_empty = (
                    raw == '' or raw is None or
                    (isinstance(raw, float) and pd.isna(raw))
                )

                # 1. Required check (TemplateField.is_required)
                if tf.is_required and is_empty:
                    row_errors.append(RowError(
                        row_number=row_num,
                        column_name=dest_field,
                        raw_value=str(raw),
                        error_code='REQUIRED_MISSING',
                        message=f"El campo '{dest_field}' es obligatorio pero está vacío.",
                        severity='error',
                    ))
                    continue

                if is_empty:
                    coerced[dest_field] = None
                    continue

                # 2. Type coercion
                coercer = TYPE_COERCERS.get(tf.field_type, TYPE_COERCERS['string'])
                try:
                    coerced[dest_field] = coercer(raw)
                except (ValueError, TypeError):
                    raw_str = str(raw)[:200]
                    row_errors.append(RowError(
                        row_number=row_num,
                        column_name=dest_field,
                        raw_value=raw_str,
                        error_code='TYPE_MISMATCH',
                        message=_build_type_error_message(raw_str, tf.field_type),
                        severity='error',
                    ))
                    continue

                raw_str = str(raw)[:200]
                coerced_val = coerced[dest_field]

                # 2b. Geographic range check (latitude/longitude)
                if tf.field_type == 'latitude' and not -90.0 <= coerced_val <= 90.0:
                    row_errors.append(RowError(
                        row_number=row_num,
                        column_name=dest_field,
                        raw_value=raw_str,
                        error_code='GEO_RANGE_FAIL',
                        message=(
                            f"'{coerced_val}' no es una latitud válida. "
                            "El valor debe estar entre -90 y 90."
                        ),
                        severity='error',
                    ))
                    continue
                if tf.field_type == 'longitude' and not -180.0 <= coerced_val <= 180.0:
                    row_errors.append(RowError(
                        row_number=row_num,
                        column_name=dest_field,
                        raw_value=raw_str,
                        error_code='GEO_RANGE_FAIL',
                        message=(
                            f"'{coerced_val}' no es una longitud válida. "
                            "El valor debe estar entre -180 y 180."
                        ),
                        severity='error',
                    ))
                    continue

                # 2c. Statistical outlier check (uses Pass-0 precomputed stats)
                spec = outlier_specs.get(dest_field)
                if spec is not None:
                    num = _to_numeric_for_stats(coerced_val)
                    if num is not None and _is_outlier(num, spec['method'], spec['threshold'], spec['stats']):
                        row_errors.append(RowError(
                            row_number=row_num,
                            column_name=dest_field,
                            raw_value=raw_str,
                            error_code='STATISTICAL_OUTLIER',
                            message=(
                                spec['rule'].custom_message
                                or f"'{coerced_val}' es un valor estadísticamente atípico "
                                   f"para el campo '{dest_field}' (método {spec['method']}, "
                                   f"umbral {spec['threshold']})."
                            ),
                            severity=spec['rule'].severity,
                        ))
                        # Outliers are typically a warning by default — do not `continue`
                        # so subsequent rules can still run on this row.

                # 3. Legacy regex validation_rule (backward compatibility)
                if tf.validation_rule:
                    try:
                        if not re.match(tf.validation_rule, str(coerced_val)):
                            row_errors.append(RowError(
                                row_number=row_num,
                                column_name=dest_field,
                                raw_value=raw_str,
                                error_code='REGEX_FAIL',
                                message=(
                                    f"El valor '{raw}' no cumple el patrón "
                                    f"de validación '{tf.validation_rule}'."
                                ),
                                severity='warning',
                            ))
                    except re.error as rex:
                        logger.warning(
                            f"Regex inválido en campo '{dest_field}': "
                            f"'{tf.validation_rule}' → {rex}"
                        )
                        row_errors.append(RowError(
                            row_number=row_num,
                            column_name=dest_field,
                            raw_value=raw_str,
                            error_code='INVALID_RULE',
                            message=(
                                f"La regla de validación '{tf.validation_rule}' "
                                f"tiene un error de sintaxis y no se pudo aplicar."
                            ),
                            severity='warning',
                        ))

                # 4. FieldValidationRule pre-import rules
                # Use .all() so that prefetch_related cache is used when available.
                all_rules = tf.validation_rules.all()
                pre_rules = [
                    r for r in all_rules
                    if r.is_active and r.phase == 'pre' and r.rule_type != 'unique_batch'
                ]
                for rule in sorted(pre_rules, key=lambda r: r.order):
                    err = _apply_rule(rule, coerced_val, raw_str, row_num, dest_field)
                    if err:
                        row_errors.append(err)

                # 5. unique_batch rules (field-level uniqueness within the import batch)
                unique_batch_rules = [
                    r for r in all_rules
                    if r.is_active and r.rule_type == 'unique_batch'
                ]
                for rule in unique_batch_rules:
                    str_val = str(coerced_val)
                    if str_val in unique_batch_seen[dest_field]:
                        msg = (
                            rule.custom_message
                            or f"El valor '{str_val}' está duplicado en el campo '{dest_field}' dentro de este lote."
                        )
                        row_errors.append(RowError(
                            row_number=row_num,
                            column_name=dest_field,
                            raw_value=raw_str,
                            error_code='UNIQUE_BATCH_FAIL',
                            message=msg,
                            severity=rule.severity,
                        ))
                    else:
                        unique_batch_seen[dest_field].add(str_val)

            # values of the same row. Runs once per row after all per-field
            # rules have populated `coerced`.
            for cc in cross_column_rules or []:
                if not cc.is_active:
                    continue
                name_a = cc.field_a.destination_field
                name_b = cc.field_b.destination_field
                val_a = coerced.get(name_a)
                val_b = coerced.get(name_b)
                if val_a is None or val_b is None:
                    continue
                if not _check_cross_column(val_a, cc.operator, val_b):
                    sym = _OP_SYMBOL.get(cc.operator, cc.operator)
                    default_msg = (
                        f"La relación '{name_a} {sym} {name_b}' no se cumple "
                        f"(valores: {name_a}={val_a!r}, {name_b}={val_b!r})."
                    )
                    row_errors.append(RowError(
                        row_number=row_num,
                        column_name=f"{name_a} {sym} {name_b}",
                        raw_value=f"({val_a!r}, {val_b!r})",
                        error_code='CROSS_COLUMN_FAIL',
                        message=cc.custom_message or default_msg,
                        severity=cc.severity,
                    ))

            # is only checked when the antecedent condition holds for this row.
            for cr in conditional_rules or []:
                if not cr.is_active:
                    continue
                name_c = cr.condition_field.destination_field
                name_t = cr.target_field.destination_field
                cond_val = coerced.get(name_c)
                target_val = coerced.get(name_t)

                if not _evaluate_condition(
                    cond_val, cr.condition_operator, cr.condition_value,
                    cr.condition_field.field_type,
                ):
                    continue   # antecedent false → assertion skipped

                if not _check_assertion(
                    target_val, cr.target_assertion, cr.target_params or {},
                    cr.target_field.field_type,
                ):
                    row_errors.append(RowError(
                        row_number=row_num,
                        column_name=f"{name_c} → {name_t}",
                        raw_value=f"({cond_val!r} ⇒ {target_val!r})",
                        error_code='CONDITIONAL_FAIL',
                        message=cr.custom_message or _build_conditional_msg(cr, cond_val, target_val),
                        severity=cr.severity,
                    ))

            # 6. Row-level duplicate detection (multi-column key)
            if duplicate_key_fields:
                key = tuple(coerced.get(k, '') for k in duplicate_key_fields)
                if key in seen_keys:
                    duplicate_count += 1
                    key_str = ', '.join(
                        f"{k}={coerced.get(k, '')}" for k in duplicate_key_fields
                    )
                    row_errors.append(RowError(
                        row_number=row_num,
                        column_name=', '.join(duplicate_key_fields),
                        raw_value=str(key),
                        error_code='DUPLICATE',
                        message=f"Fila duplicada en este lote ({key_str}).",
                        severity='warning',
                    ))
                else:
                    seen_keys.add(key)

            errors.extend(row_errors)

            # A row is invalid only if it has at least one 'error' severity entry
            has_blocking_error = any(e.severity == 'error' for e in row_errors)
            if not has_blocking_error:
                valid_rows.append(coerced if coerced else row_dict)

        # ── Build validation summary ──────────────────────────────────────────
        total = len(df)
        error_count = sum(1 for e in errors if e.severity == 'error')
        warning_count = sum(1 for e in errors if e.severity == 'warning')

        errors_by_type: dict = defaultdict(int)
        errors_by_column: dict = defaultdict(int)
        for e in errors:
            errors_by_type[e.error_code] += 1
            if e.column_name:
                errors_by_column[e.column_name] += 1

        summary = ValidationSummary(
            total_rows=total,
            valid_rows=len(valid_rows),
            error_rows=error_count,
            warning_rows=warning_count,
            error_rate_pct=round(error_count / total * 100, 1) if total > 0 else 0.0,
            errors_by_type=dict(errors_by_type),
            errors_by_column=dict(errors_by_column),
        )

        has_fatal = any(e.severity == 'fatal' for e in errors)
        return ValidationResult(
            valid_rows=valid_rows,
            errors=errors,
            total_input_rows=total,
            valid_count=len(valid_rows),
            error_count=error_count,
            duplicate_count=duplicate_count,
            has_fatal_errors=has_fatal,
            summary=summary,
        )

    def _precompute_outlier_specs(self, df: pd.DataFrame, fields: list) -> dict:
        """
        Walk all `statistical_outlier` rules and precompute the statistics
        they need (mean/std for zscore, Q1/Q3 for IQR, mean for pct_deviation).

        Returns: { dest_field → { 'rule': FieldValidationRule,
                                  'method': str,
                                  'threshold': float,
                                  'stats': dict } }

        Fields whose sample is too small or whose values aren't numeric/temporal
        are silently skipped — outlier detection on insufficient data is
        meaningless and should never block an import.
        """
        specs: dict = {}
        for tf in fields:
            for rule in tf.validation_rules.all():
                if (
                    not rule.is_active
                    or rule.phase != 'pre'
                    or rule.rule_type != 'statistical_outlier'
                ):
                    continue
                method = rule.params.get('method', 'zscore')
                try:
                    threshold = float(rule.params.get('threshold', 3.0))
                except (TypeError, ValueError):
                    continue
                if tf.destination_field not in df.columns:
                    continue
                coercer = TYPE_COERCERS.get(tf.field_type)
                if coercer is None:
                    continue
                numeric_values: list = []
                for raw in df[tf.destination_field]:
                    if raw == '' or raw is None or (isinstance(raw, float) and pd.isna(raw)):
                        continue
                    try:
                        v = coercer(raw)
                    except (ValueError, TypeError):
                        continue
                    num = _to_numeric_for_stats(v)
                    if num is not None:
                        numeric_values.append(num)
                stats = _compute_outlier_stats(numeric_values, method)
                if stats is None:
                    continue
                specs[tf.destination_field] = {
                    'rule': rule, 'method': method,
                    'threshold': threshold, 'stats': stats,
                }
        return specs

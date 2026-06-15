"""
ColumnTypeDetector
==================
Given a list of detected headers and a sample of preview rows (up to 10),
infer the most appropriate field_type for each column.

Detection priority (most specific first):
  boolean > integer > decimal > date > datetime > string

An 80% threshold on non-empty sample values is required to assign a type.
Falls back to 'string' if no type reaches the threshold.

Reuses TYPE_COERCERS from validation_service so that detection and
validation share the exact same parsing logic.
"""
import re
from typing import Dict, List

from .validation_service import TYPE_COERCERS

THRESHOLD = 0.80

# Headers containing any of these tokens (case-insensitive, after normalisation)
DATE_HEADER_TOKENS = {
    'fecha', 'date', 'fec', 'dat',
    'nacimiento', 'inicio', 'fin', 'alta', 'baja', 'vencimiento',
}

# Boolean keyword set — mirrors TYPE_COERCERS['boolean'].
# We check keyword membership directly instead of using the coercer because
# the boolean coercer never raises (returns True/False), so _coerce_ratio
# would report 100% for any column.
BOOLEAN_KEYWORDS = {'true', 'false', '1', '0', 'yes', 'no', 'si', 'sí', 'y'}

# Types tested via _coerce_ratio, in priority order (boolean handled separately).
DETECTION_ORDER = ['integer', 'decimal', 'date', 'datetime']

def _is_empty(value) -> bool:
    """Return True if the cell should be skipped (null / empty / nan)."""
    if value is None:
        return True
    return str(value).strip().lower() in ('', 'nan', 'none', 'nat')

def _header_suggests_date(header: str) -> bool:
    """Return True if the column name contains a date-related keyword."""
    normalised = re.sub(r'[_\- ]+', ' ', header.lower())
    tokens = set(normalised.split())
    return bool(tokens & DATE_HEADER_TOKENS)

def _try_coerce(fn, value) -> bool:
    try:
        fn(value)
        return True
    except Exception:
        return False

def _coerce_ratio(values: list, type_name: str) -> float:
    """Fraction of non-empty values that successfully coerce to type_name."""
    non_empty = [v for v in values if not _is_empty(v)]
    if not non_empty:
        return 0.0
    coercer = TYPE_COERCERS[type_name]
    successes = sum(_try_coerce(coercer, v) for v in non_empty)
    return successes / len(non_empty)

def _detect_type(header: str, values: list) -> str:
    """Detect the best field_type for a single column."""
    non_empty = [v for v in values if not _is_empty(v)]
    if not non_empty:
        return 'string'

    if _header_suggests_date(header):
        for t in ('date', 'datetime'):
            if _coerce_ratio(values, t) >= THRESHOLD:
                return t
        # Header suggests date but values don't parse — fall through.

    # --- Boolean (keyword-membership, not coercer-based) ---
    bool_hits = sum(
        1 for v in non_empty
        if str(v).strip().lower() in BOOLEAN_KEYWORDS
    )
    if bool_hits / len(non_empty) >= THRESHOLD:
        return 'boolean'

    # --- integer, decimal, date, datetime ---
    for type_name in DETECTION_ORDER:
        if _coerce_ratio(values, type_name) >= THRESHOLD:
            return type_name

    return 'string'

class ColumnTypeDetector:
    """
    Stateless service. Call detect_types() with headers and preview rows;
    receive a dict mapping each header to its inferred field_type.
    """

    def detect_types(
        self,
        detected_headers: List[str],
        preview_rows: List[dict],
    ) -> Dict[str, str]:
        """
        Args:
            detected_headers: Column header strings in order.
            preview_rows:     List of dicts (one per row); each dict maps
                              header → raw cell value.

        Returns:
            { header: field_type } for every header in detected_headers.
        """
        return {
            header: _detect_type(header, [row.get(header) for row in preview_rows])
            for header in detected_headers
        }

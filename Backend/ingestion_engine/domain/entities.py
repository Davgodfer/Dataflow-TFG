"""
Pure Python dataclasses — zero Django/DB imports.
These entities travel between service layers as plain data containers.
"""
from dataclasses import dataclass, field
from typing import Optional


@dataclass
class FilePreview:
    """
    Result of HeaderDetectionService.detect().
    Carries the raw headers found in the file plus a small row sample.
    """
    detected_headers: list
    preview_rows: list
    sheet_name: Optional[str]
    header_row_index: int
    total_rows_estimate: int
    file_type: str          # 'excel' | 'csv' | 'txt'
    warnings: list = field(default_factory=list)


@dataclass
class MappingSpec:
    """
    The resolved mapping after the user confirms in Step 2.
    source_header (file column) -> destination_field (DB column).
    """
    mapping: dict           # { "PartNumber": "part_number", ... }
    unmapped_sources: list  # Source headers with no target assigned
    unmapped_destinations: list  # Required destination fields with no source


@dataclass
class RowError:
    row_number: int
    column_name: str
    raw_value: str
    error_code: str         # REQUIRED_MISSING | TYPE_MISMATCH | REGEX_FAIL | DUPLICATE
    message: str
    severity: str = 'error'  # 'warning' | 'error' | 'fatal'


@dataclass
class ValidationResult:
    """
    Full output of ValidationService.validate().
    Contains the clean rows ready for import and all row-level errors.
    """
    valid_rows: list
    errors: list
    total_input_rows: int
    valid_count: int
    error_count: int
    duplicate_count: int
    has_fatal_errors: bool
    summary: Optional['ValidationSummary'] = None


@dataclass
class ValidationSummary:
    """Aggregated statistics from ValidationService.validate()."""
    total_rows: int
    valid_rows: int
    error_rows: int
    warning_rows: int
    error_rate_pct: float
    errors_by_type: dict   # { 'REQUIRED_MISSING': 3, 'TYPE_MISMATCH': 2, ... }
    errors_by_column: dict  # { 'precio': 4, 'fecha_alta': 1, ... }


@dataclass
class ImportResult:
    """Final result returned by ImportExecutor.execute()."""
    job_id: str
    status: str              # 'completed' | 'failed'
    imported_rows: int
    error_rows: int
    skipped_rows: int
    duration_seconds: float
    merge_executed: bool
    errors: list
    message: str
    validation_summary: Optional['ValidationSummary'] = None
    post_validation: Optional['PostValidationResult'] = None


@dataclass
class PostViolation:
    """
    A single post-import constraint violation found in the active table.
    """
    field: str           # destination_field name
    rule_type: str       # 'unique_table' | 'ref_integrity'
    affected_count: int  # number of rows affected
    sample_values: list  # up to 5 example violating values


@dataclass
class PostValidationResult:
    """
    Aggregated result of PostImportValidator.validate().
    Contains all constraint violations found after the merge.
    """
    violations: list   # List[PostViolation]
    has_violations: bool

    @property
    def total_affected(self) -> int:
        return sum(v.affected_count for v in self.violations)

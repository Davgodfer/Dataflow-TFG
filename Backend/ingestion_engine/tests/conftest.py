"""
Shared pytest fixtures and lightweight fakes for ingestion_engine tests.

ValidationService only relies on duck-typed attributes of TemplateField and
FieldValidationRule. Building real ORM instances would force every test to
hit the database; instead we expose dataclass-based fakes plus factory
fixtures that produce ready-to-use field/rule objects.
"""
from dataclasses import dataclass, field
from typing import Any, Optional

import pandas as pd
import pytest


@dataclass
class FakeRule:
    """Mirror of FieldValidationRule public surface used by ValidationService."""
    rule_type: str
    params: dict = field(default_factory=dict)
    severity: str = 'error'
    custom_message: str = ''
    is_active: bool = True
    order: int = 0
    phase: str = 'pre'
    pk: int = 0


class _FakeRulesManager:
    """Implements the .all() interface used in validation_service.py."""

    def __init__(self, rules: list):
        self._rules = rules

    def all(self):
        return list(self._rules)


@dataclass
class FakeField:
    """Mirror of TemplateField public surface used by ValidationService."""
    destination_field: str
    field_type: str = 'string'
    is_required: bool = False
    validation_rule: Optional[str] = None
    rules: list = field(default_factory=list)

    @property
    def validation_rules(self):
        return _FakeRulesManager(self.rules)


# ── Factory fixtures ─────────────────────────────────────────────────────────

@pytest.fixture
def make_field():
    """Factory: build a FakeField in one call.

    Usage:
        f = make_field('email', field_type='string', rules=[make_rule('email_format')])
    """
    def _factory(destination_field: str, **kwargs) -> FakeField:
        rules = kwargs.pop('rules', [])
        return FakeField(destination_field=destination_field, rules=rules, **kwargs)
    return _factory


@pytest.fixture
def make_rule():
    """Factory: build a FakeRule in one call."""
    def _factory(rule_type: str, **kwargs) -> FakeRule:
        return FakeRule(rule_type=rule_type, **kwargs)
    return _factory


@dataclass
class FakeCrossRule:
    """Mirror of CrossColumnRule public surface used by ValidationService."""
    field_a: FakeField
    operator: str   # 'lt', 'lte', 'gt', 'gte', 'eq', 'neq'
    field_b: FakeField
    severity: str = 'error'
    custom_message: str = ''
    is_active: bool = True
    order: int = 0


@pytest.fixture
def make_cross_rule():
    """Factory: build a FakeCrossRule in one call."""
    def _factory(field_a: FakeField, operator: str, field_b: FakeField, **kwargs) -> FakeCrossRule:
        return FakeCrossRule(field_a=field_a, operator=operator, field_b=field_b, **kwargs)
    return _factory


@dataclass
class FakeConditionalRule:
    """Mirror of ConditionalRule public surface used by ValidationService."""
    condition_field: FakeField
    condition_operator: str          # eq/neq/lt/lte/gt/gte/is_empty/is_not_empty
    condition_value: str
    target_field: FakeField
    target_assertion: str            # required/must_be_empty/min_value/max_value/allowed_values
    target_params: dict = field(default_factory=dict)
    severity: str = 'error'
    custom_message: str = ''
    is_active: bool = True
    order: int = 0


@pytest.fixture
def make_conditional_rule():
    """Factory: build a FakeConditionalRule in one call."""
    def _factory(condition_field: FakeField, condition_operator: str,
                 target_field: FakeField, target_assertion: str,
                 condition_value: str = '', **kwargs) -> FakeConditionalRule:
        return FakeConditionalRule(
            condition_field=condition_field,
            condition_operator=condition_operator,
            condition_value=condition_value,
            target_field=target_field,
            target_assertion=target_assertion,
            **kwargs,
        )
    return _factory


@pytest.fixture
def make_df():
    """Factory: build a pandas DataFrame from a list of row dicts."""
    def _factory(rows: list[dict]) -> pd.DataFrame:
        return pd.DataFrame(rows)
    return _factory


# ── Helpers exposed for tests ────────────────────────────────────────────────

def errors_for(result, error_code: str) -> list:
    """Filter errors by error_code from a ValidationResult."""
    return [e for e in result.errors if e.error_code == error_code]


def has_error(result, error_code: str, column: Optional[str] = None) -> bool:
    """Quick predicate: does the result contain an error with given code (and column)?"""
    for e in result.errors:
        if e.error_code != error_code:
            continue
        if column is not None and e.column_name != column:
            continue
        return True
    return False

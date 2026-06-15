"""
Sigue el mismo patrón que test_url_reachability.py: el chequeo vive en
ImportExecutor (no en ValidationService) y se mockea `dns.resolver.Resolver.resolve`
para no hacer consultas DNS reales.
"""
from unittest.mock import MagicMock, patch
import pytest

import pandas as pd
import dns.resolver
import dns.exception

from ingestion_engine.services.import_executor import ImportExecutor
from ingestion_engine.tests.conftest import FakeField, FakeRule

def _make_field_with_mx_rule(col_name='email_col', active=True, timeout=5, severity='error', custom_message=''):
    rule = FakeRule(
        rule_type='email_reachable',
        params={'timeout': timeout},
        severity=severity,
        is_active=active,
        custom_message=custom_message,
    )
    return FakeField(destination_field=col_name, field_type='string', rules=[rule])

def _check(df, fields):
    return ImportExecutor._check_email_mx_reachability(df, fields)

@pytest.fixture
def patch_resolver():
    """Yields the patched Resolver class so each test wires its own resolve side-effect."""
    with patch('ingestion_engine.services.import_executor.dns.resolver.Resolver') as MockResolverCls:
        mock_resolver = MagicMock()
        MockResolverCls.return_value = mock_resolver
        yield mock_resolver

class TestCheckEmailMxReachability:

    def test_no_email_reachable_rules_returns_empty(self):
        """Campos sin regla email_reachable se ignoran sin tocar DNS."""
        field = FakeField(destination_field='name', field_type='string',
                          rules=[FakeRule(rule_type='required')])
        df = pd.DataFrame({'name': ['Alice', 'Bob']})
        assert _check(df, [field]) == []

    def test_inactive_rule_is_skipped(self, patch_resolver):
        field = _make_field_with_mx_rule(active=False)
        df = pd.DataFrame({'email_col': ['user@example.com']})
        assert _check(df, [field]) == []
        patch_resolver.resolve.assert_not_called()

    def test_reachable_domain_produces_no_error(self, patch_resolver):
        """Resolver devuelve una respuesta no vacía → sin error."""
        field = _make_field_with_mx_rule()
        df = pd.DataFrame({'email_col': ['user@example.com']})

        patch_resolver.resolve.return_value = [MagicMock()]  # 1 registro MX

        errors = _check(df, [field])
        assert errors == []
        patch_resolver.resolve.assert_called_once_with('example.com', 'MX')

    def test_nxdomain_produces_error(self, patch_resolver):
        field = _make_field_with_mx_rule()
        df = pd.DataFrame({'email_col': ['user@no-existe-aaa.zzz']})

        patch_resolver.resolve.side_effect = dns.resolver.NXDOMAIN()

        errors = _check(df, [field])
        assert len(errors) == 1
        assert errors[0].error_code == 'EMAIL_MX_UNREACHABLE'
        assert errors[0].column_name == 'email_col'
        assert errors[0].raw_value == 'user@no-existe-aaa.zzz'
        assert errors[0].row_number == 2  # 1ª fila de datos (header = fila 1)
        assert 'NXDOMAIN' in errors[0].message or 'inexistente' in errors[0].message

    def test_no_answer_produces_error(self, patch_resolver):
        """Dominio que existe pero sin registros MX."""
        field = _make_field_with_mx_rule(severity='warning')
        df = pd.DataFrame({'email_col': ['user@no-mx.com']})

        patch_resolver.resolve.side_effect = dns.resolver.NoAnswer()

        errors = _check(df, [field])
        assert len(errors) == 1
        assert errors[0].severity == 'warning'
        assert errors[0].error_code == 'EMAIL_MX_UNREACHABLE'

    def test_dns_timeout_produces_error(self, patch_resolver):
        field = _make_field_with_mx_rule(timeout=1)
        df = pd.DataFrame({'email_col': ['user@slow.com']})

        patch_resolver.resolve.side_effect = dns.exception.Timeout()

        errors = _check(df, [field])
        assert len(errors) == 1
        assert errors[0].error_code == 'EMAIL_MX_UNREACHABLE'

    def test_domain_cache_avoids_duplicate_lookups(self, patch_resolver):
        """Múltiples emails del mismo dominio resuelven el dominio una sola vez."""
        field = _make_field_with_mx_rule()
        df = pd.DataFrame({'email_col': [
            'alice@empresa.com',
            'bob@empresa.com',
            'carlos@empresa.com',
        ]})

        patch_resolver.resolve.return_value = [MagicMock()]

        errors = _check(df, [field])
        assert errors == []
        # Cache: solo 1 llamada DNS para los 3 emails del mismo dominio.
        assert patch_resolver.resolve.call_count == 1

    def test_cached_failure_propagates_to_all_rows(self, patch_resolver):
        """Si el dominio falla, todas las filas con ese dominio generan error (vía cache)."""
        field = _make_field_with_mx_rule()
        df = pd.DataFrame({'email_col': [
            'alice@dead-domain.zzz',
            'bob@dead-domain.zzz',
        ]})

        patch_resolver.resolve.side_effect = dns.resolver.NXDOMAIN()

        errors = _check(df, [field])
        assert len(errors) == 2
        assert all(e.error_code == 'EMAIL_MX_UNREACHABLE' for e in errors)
        # Pero solo 1 lookup DNS, gracias al cache.
        assert patch_resolver.resolve.call_count == 1

    def test_values_with_bad_format_generate_format_error(self, patch_resolver):
        """Valores que no cumplen el regex de email → EMAIL_FORMAT_FAIL, sin lookup MX."""
        field = _make_field_with_mx_rule()
        df = pd.DataFrame({'email_col': ['no-es-email', 'tampoco@', 'sin-tld@x', '']})

        errors = _check(df, [field])
        # 3 errores de formato (la cadena vacía se omite). Cero llamadas DNS.
        assert len(errors) == 3
        assert all(e.error_code == 'EMAIL_FORMAT_FAIL' for e in errors)
        patch_resolver.resolve.assert_not_called()

    def test_format_check_runs_before_mx_check(self, patch_resolver):
        """Email mal formado → solo error de formato, NO se intenta MX."""
        field = _make_field_with_mx_rule()
        df = pd.DataFrame({'email_col': ['malo@', 'bueno@gmail.com']})

        patch_resolver.resolve.return_value = [MagicMock()]  # gmail OK

        errors = _check(df, [field])
        # 1 error de formato para 'malo@', 0 para gmail.com
        assert len(errors) == 1
        assert errors[0].error_code == 'EMAIL_FORMAT_FAIL'
        assert errors[0].raw_value == 'malo@'
        # El resolver solo se llamó UNA vez (para gmail.com, no para 'malo@')
        patch_resolver.resolve.assert_called_once_with('gmail.com', 'MX')

    def test_none_and_empty_values_skipped(self, patch_resolver):
        field = _make_field_with_mx_rule()
        df = pd.DataFrame({'email_col': [None, '', '   ']})

        errors = _check(df, [field])
        assert errors == []
        patch_resolver.resolve.assert_not_called()

    def test_custom_message_used_when_set(self, patch_resolver):
        field = _make_field_with_mx_rule(custom_message='Email inválido — dominio no encontrado')
        df = pd.DataFrame({'email_col': ['user@aaaaaa.zzz']})

        patch_resolver.resolve.side_effect = dns.resolver.NXDOMAIN()

        errors = _check(df, [field])
        assert errors[0].message == 'Email inválido — dominio no encontrado'

    def test_column_not_in_dataframe_is_skipped(self, patch_resolver):
        field = _make_field_with_mx_rule(col_name='missing_col')
        df = pd.DataFrame({'other_col': ['value']})

        errors = _check(df, [field])
        assert errors == []
        patch_resolver.resolve.assert_not_called()

    def test_domain_extraction_is_case_insensitive(self, patch_resolver):
        """El dominio se normaliza a lowercase antes de resolver."""
        field = _make_field_with_mx_rule()
        df = pd.DataFrame({'email_col': ['user@EXAMPLE.COM']})

        patch_resolver.resolve.return_value = [MagicMock()]

        _check(df, [field])
        patch_resolver.resolve.assert_called_once_with('example.com', 'MX')

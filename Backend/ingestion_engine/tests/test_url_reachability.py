"""
Tests for F-09b URL reachability checks in ImportExecutor.

       not in ValidationService. No real HTTP requests are made in tests.
"""
from unittest.mock import MagicMock, patch
import pytest

import httpx

from ingestion_engine.services.import_executor import ImportExecutor
from ingestion_engine.tests.conftest import FakeField, FakeRule

def _make_field_with_url_rule(col_name='url_col', active=True, timeout=5, severity='warning'):
    rule = FakeRule(
        rule_type='url_reachable',
        params={'timeout': timeout},
        severity=severity,
        is_active=active,
    )
    return FakeField(destination_field=col_name, field_type='string', rules=[rule])

def _check(df, fields):
    return ImportExecutor._check_url_reachability(df, fields)

# ── Basic reachability tests ──────────────────────────────────────────────────

class TestCheckUrlReachability:

    def test_no_url_reachable_rules_returns_empty(self):
        """Fields without url_reachable rules are skipped."""
        import pandas as pd
        field = FakeField(destination_field='name', field_type='string',
                          rules=[FakeRule(rule_type='required')])
        df = pd.DataFrame({'name': ['Alice', 'Bob']})
        assert _check(df, [field]) == []

    def test_inactive_rule_is_skipped(self):
        """Inactive url_reachable rule does not trigger HTTP checks."""
        import pandas as pd
        field = _make_field_with_url_rule(active=False)
        df = pd.DataFrame({'url_col': ['https://example.com']})
        assert _check(df, [field]) == []

    def test_reachable_url_produces_no_error(self):
        """200-class response → no error generated."""
        import pandas as pd
        field = _make_field_with_url_rule()
        df = pd.DataFrame({'url_col': ['https://example.com']})

        mock_response = MagicMock()
        mock_response.status_code = 200

        with patch('ingestion_engine.services.import_executor.httpx.Client') as MockClient:
            mock_client = MagicMock()
            MockClient.return_value.__enter__.return_value = mock_client
            mock_client.head.return_value = mock_response
            errors = _check(df, [field])

        assert errors == []
        mock_client.head.assert_called_once_with('https://example.com', timeout=5.0)

    def test_404_response_produces_error(self):
        """HTTP 4xx → URL_UNREACHABLE error."""
        import pandas as pd
        field = _make_field_with_url_rule(severity='warning')
        df = pd.DataFrame({'url_col': ['https://example.com/notfound']})

        mock_response = MagicMock()
        mock_response.status_code = 404

        with patch('ingestion_engine.services.import_executor.httpx.Client') as MockClient:
            mock_client = MagicMock()
            MockClient.return_value.__enter__.return_value = mock_client
            mock_client.head.return_value = mock_response
            # The method raises HTTPStatusError for 4xx
            mock_client.head.side_effect = httpx.HTTPStatusError(
                'HTTP 404', request=MagicMock(), response=mock_response
            )
            errors = _check(df, [field])

        assert len(errors) == 1
        assert errors[0].error_code == 'URL_UNREACHABLE'
        assert errors[0].severity == 'warning'
        assert errors[0].column_name == 'url_col'
        assert errors[0].row_number == 2  # row 2 = first data row (header=1)

    def test_timeout_produces_error(self):
        """Connection timeout → URL_UNREACHABLE error."""
        import pandas as pd
        field = _make_field_with_url_rule(timeout=1, severity='error')
        df = pd.DataFrame({'url_col': ['https://slow.example.com']})

        with patch('ingestion_engine.services.import_executor.httpx.Client') as MockClient:
            mock_client = MagicMock()
            MockClient.return_value.__enter__.return_value = mock_client
            mock_client.head.side_effect = httpx.TimeoutException('timed out')
            errors = _check(df, [field])

        assert len(errors) == 1
        assert errors[0].error_code == 'URL_UNREACHABLE'
        assert errors[0].severity == 'error'

    def test_multiple_rows_checked(self):
        """Each non-empty URL value in the column is checked."""
        import pandas as pd
        field = _make_field_with_url_rule()
        df = pd.DataFrame({'url_col': [
            'https://ok.com',
            '',               # empty → skipped
            'https://fail.com',
        ]})

        def head_side_effect(url, timeout):
            if 'fail' in url:
                raise httpx.ConnectError('refused')
            resp = MagicMock()
            resp.status_code = 200
            return resp

        with patch('ingestion_engine.services.import_executor.httpx.Client') as MockClient:
            mock_client = MagicMock()
            MockClient.return_value.__enter__.return_value = mock_client
            mock_client.head.side_effect = head_side_effect
            errors = _check(df, [field])

        assert len(errors) == 1
        assert errors[0].raw_value == 'https://fail.com'
        assert errors[0].row_number == 4  # 3rd data row (1-based + header=1)

    def test_none_and_empty_values_skipped(self):
        """None and empty strings are not checked (not a URL)."""
        import pandas as pd
        field = _make_field_with_url_rule()
        df = pd.DataFrame({'url_col': [None, '', '   ']})

        with patch('ingestion_engine.services.import_executor.httpx.Client') as MockClient:
            mock_client = MagicMock()
            MockClient.return_value.__enter__.return_value = mock_client
            errors = _check(df, [field])

        mock_client.head.assert_not_called()
        assert errors == []

    def test_custom_message_used_when_set(self):
        """custom_message on the rule overrides the auto-generated error message."""
        import pandas as pd
        rule = FakeRule(
            rule_type='url_reachable', params={'timeout': 3},
            severity='warning', is_active=True,
            custom_message='Este enlace no funciona',
        )
        field = FakeField(destination_field='url_col', field_type='string', rules=[rule])
        df = pd.DataFrame({'url_col': ['https://broken.example.com']})

        with patch('ingestion_engine.services.import_executor.httpx.Client') as MockClient:
            mock_client = MagicMock()
            MockClient.return_value.__enter__.return_value = mock_client
            mock_client.head.side_effect = httpx.ConnectError('refused')
            errors = _check(df, [field])

        assert errors[0].message == 'Este enlace no funciona'

    def test_column_not_in_dataframe_is_skipped(self):
        """If the field's column is absent from the DataFrame, no crash."""
        import pandas as pd
        field = _make_field_with_url_rule(col_name='missing_col')
        df = pd.DataFrame({'other_col': ['value']})

        with patch('ingestion_engine.services.import_executor.httpx.Client') as MockClient:
            mock_client = MagicMock()
            MockClient.return_value.__enter__.return_value = mock_client
            errors = _check(df, [field])

        mock_client.head.assert_not_called()
        assert errors == []

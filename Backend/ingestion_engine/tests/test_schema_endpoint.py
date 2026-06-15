"""
DB-backed integration tests for POST /api/ingestion/schemas/.

because FIELD_TYPE_CHOICES was a hardcoded set out of sync with the model).

We mock TableProvisioningService.provision so the test does not actually
create PostgreSQL tables. The view's payload validation runs in full.
"""
from unittest.mock import patch

import pytest
from django.contrib.auth import get_user_model
from rest_framework.test import APIClient

SCHEMAS_URL = '/api/ingestion/schemas/'

@pytest.fixture
def user(db):
    User = get_user_model()
    return User.objects.create_user(username='tester', password='irrelevant')

@pytest.fixture
def auth_client(user) -> APIClient:
    client = APIClient()
    client.force_authenticate(user=user)
    return client

@pytest.fixture(autouse=True)
def mock_provisioner():
    """Skip the real PostgreSQL DDL — we only care about payload validation."""
    target = 'ingestion_engine.api.views.schemas.TableProvisioningService'
    with patch(target) as cls:
        cls.return_value.provision.return_value = {
            'tables_created': ['_staging', '_historico', ''],
            'procedure_created': True,
        }
        yield cls

def _payload(table_name: str, field_type: str, *, name: str = None) -> dict:
    return {
        'name': name or f'Schema {table_name}',
        'description': '',
        'table_name': table_name,
        'fields': [
            {
                'source_header': 'ID',
                'name': 'id_value',
                'type': field_type,
                'required': True,
                'is_key': True,
                'order': 1,
            },
        ],
    }

# ── Authentication / authorization ───────────────────────────────────────────

class TestAuth:
    def test_unauthenticated_request_rejected(self, db):
        client = APIClient()
        response = client.post(SCHEMAS_URL, _payload('test_unauth', 'string'), format='json')
        assert response.status_code in (401, 403)

# ── Top-level field validation ────────────────────────────────────────────────

class TestTopLevelValidation:
    def test_missing_name_returns_400(self, auth_client):
        payload = _payload('valid_name', 'string')
        payload['name'] = ''
        r = auth_client.post(SCHEMAS_URL, payload, format='json')
        assert r.status_code == 400
        assert 'name' in r.data['errors']

    def test_missing_table_name_returns_400(self, auth_client):
        payload = _payload('placeholder', 'string')
        payload['table_name'] = ''
        r = auth_client.post(SCHEMAS_URL, payload, format='json')
        assert r.status_code == 400
        assert 'table_name' in r.data['errors']

    def test_invalid_table_name_format_returns_400(self, auth_client):
        # The view auto-lowercases input via `.strip().lower()` before validating,
        # so uppercase alone is normalized — it's not invalid. The regex
        # `^[a-z][a-z0-9_]{0,62}$` rejects hyphens, spaces, and leading digits.
        for bad in ['has-hyphen', '1starts_with_digit', 'has space', '_underscore_first']:
            r = auth_client.post(SCHEMAS_URL, _payload(bad, 'string'), format='json')
            assert r.status_code == 400, f"Expected 400 for {bad!r}, got {r.status_code}"
            assert 'table_name' in r.data['errors']

    def test_uppercase_table_name_is_normalized_not_rejected(self, auth_client):
        # Documents that the view lowercases the table_name; not a bug.
        r = auth_client.post(SCHEMAS_URL, _payload('MyTable', 'string'), format='json')
        assert r.status_code == 201
        assert r.data['table_name'] == 'mytable'

    def test_no_fields_returns_400(self, auth_client):
        payload = _payload('valid_name', 'string')
        payload['fields'] = []
        r = auth_client.post(SCHEMAS_URL, payload, format='json')
        assert r.status_code == 400
        assert 'fields' in r.data['errors']

    def test_no_key_field_returns_400(self, auth_client):
        payload = _payload('valid_name', 'string')
        payload['fields'][0]['is_key'] = False
        r = auth_client.post(SCHEMAS_URL, payload, format='json')
        assert r.status_code == 400
        assert 'fields' in r.data['errors']

class TestFieldTypeAcceptance:
    """
    Before the fix it was a hardcoded {'string','integer','decimal','date',
    returned 400 for any field declared as time/latitude/longitude.
"""

    @pytest.mark.parametrize('field_type', [
        'string', 'integer', 'decimal',
        'date', 'datetime', 'boolean',
        'time', 'latitude', 'longitude',
    ])
    def test_all_supported_types_accepted(self, auth_client, field_type):
        # Unique table_name per parametrization to avoid collision.
        table_name = f'tbl_{field_type}_{abs(hash(field_type)) % 10000}'
        r = auth_client.post(
            SCHEMAS_URL,
            _payload(table_name, field_type),
            format='json',
        )
        assert r.status_code == 201, (
            f"Expected 201 for type={field_type}, got {r.status_code}: {r.data}"
        )

    def test_unknown_type_rejected_with_full_options_list(self, auth_client):
        r = auth_client.post(SCHEMAS_URL, _payload('tbl_bad', 'foobar'), format='json')
        assert r.status_code == 400
        msg = r.data['field_errors'][0]['type']
        for t in ('string', 'integer', 'decimal', 'date', 'datetime',
                  'boolean', 'time', 'latitude', 'longitude'):
            assert t in msg, f"'{t}' missing from error message: {msg!r}"

# ── Happy path: full schema creation ──────────────────────────────────────────

class TestSchemaCreation:
    def test_creates_template_and_fields(self, auth_client):
        from ingestion_engine.models import DatasetTemplate, TemplateField

        payload = {
            'name': 'Coordenadas Madrid',
            'description': 'Test schema',
            'table_name': 'puntos_madrid',
            'fields': [
                {'name': 'id_punto', 'type': 'integer', 'required': True, 'is_key': True, 'order': 1},
                {'name': 'lat',      'type': 'latitude',  'required': True, 'is_key': False, 'order': 2},
                {'name': 'lon',      'type': 'longitude', 'required': True, 'is_key': False, 'order': 3},
                {'name': 'visitado', 'type': 'time',      'required': False, 'is_key': False, 'order': 4},
            ],
        }
        r = auth_client.post(SCHEMAS_URL, payload, format='json')
        assert r.status_code == 201, r.data
        assert r.data['name'] == 'Coordenadas Madrid'
        assert r.data['field_count'] == 4

        template = DatasetTemplate.objects.get(table_name='puntos_madrid')
        types = {f.destination_field: f.field_type for f in template.fields.all()}
        assert types == {
            'id_punto': 'integer',
            'lat': 'latitude',
            'lon': 'longitude',
            'visitado': 'time',
        }

    def test_duplicate_table_name_rejected(self, auth_client):
        from ingestion_engine.models import DatasetTemplate

        DatasetTemplate.objects.create(
            name='Existing', table_name='ya_existe', target_table='ya_existe_staging',
            import_strategy='staging_merge', is_active=True,
        )
        r = auth_client.post(SCHEMAS_URL, _payload('ya_existe', 'string'), format='json')
        assert r.status_code == 400
        assert 'table_name' in r.data['errors']

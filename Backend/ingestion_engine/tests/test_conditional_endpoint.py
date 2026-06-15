"""
DB-backed integration tests for /api/ingestion/schemas/<id>/conditional-rules/
and /api/ingestion/conditional-rules/<id>/.
"""
import pytest
from django.contrib.auth import get_user_model
from rest_framework.test import APIClient

@pytest.fixture
def user(db):
    return get_user_model().objects.create_user(username='cond-tester', password='irrelevant')

@pytest.fixture
def auth_client(user) -> APIClient:
    client = APIClient()
    client.force_authenticate(user=user)
    return client

@pytest.fixture
def schema_with_fields(db, user):
    from ingestion_engine.models import DatasetTemplate, TemplateField
    template = DatasetTemplate.objects.create(
        name='Cond Test', table_name='cond_test',
        target_table='cond_test_staging', import_strategy='staging_merge',
        is_active=True, created_by=user,
    )
    fields = {
        'tipo':         TemplateField.objects.create(template=template, source_header='Tipo',     destination_field='tipo',         field_type='string',  order=1),
        'proveedor':    TemplateField.objects.create(template=template, source_header='Proveed.', destination_field='proveedor',    field_type='string',  order=2),
        'tiene_desc':   TemplateField.objects.create(template=template, source_header='Desc?',    destination_field='tiene_desc',   field_type='boolean', order=3),
        'porcentaje':   TemplateField.objects.create(template=template, source_header='Pct',      destination_field='porcentaje',   field_type='decimal', order=4),
    }
    return template, fields

def _list_url(template_id): return f'/api/ingestion/schemas/{template_id}/conditional-rules/'
def _detail_url(rule_id):   return f'/api/ingestion/conditional-rules/{rule_id}/'

class TestAuth:
    def test_unauthenticated_rejected(self, db, schema_with_fields):
        template, _ = schema_with_fields
        r = APIClient().get(_list_url(template.pk))
        assert r.status_code in (401, 403)

class TestListCreate:
    def test_empty_list(self, auth_client, schema_with_fields):
        template, _ = schema_with_fields
        r = auth_client.get(_list_url(template.pk))
        assert r.status_code == 200 and r.data == []

    def test_create_required_assertion(self, auth_client, schema_with_fields):
        template, fields = schema_with_fields
        r = auth_client.post(_list_url(template.pk), {
            'condition_field':    fields['tipo'].pk,
            'condition_operator': 'eq',
            'condition_value':    'externo',
            'target_field':       fields['proveedor'].pk,
            'target_assertion':   'required',
            'severity':           'error',
        }, format='json')
        assert r.status_code == 201, r.data
        assert r.data['operator_symbol'] == '='
        assert r.data['assertion_label'] == 'es obligatorio'
        assert r.data['condition_field_name'] == 'tipo'
        assert r.data['target_field_name']    == 'proveedor'

    def test_create_min_value_with_params(self, auth_client, schema_with_fields):
        template, fields = schema_with_fields
        r = auth_client.post(_list_url(template.pk), {
            'condition_field':    fields['tiene_desc'].pk,
            'condition_operator': 'eq',
            'condition_value':    'true',
            'target_field':       fields['porcentaje'].pk,
            'target_assertion':   'min_value',
            'target_params':      {'min': '0.01'},
        }, format='json')
        assert r.status_code == 201, r.data

    def test_unknown_schema_returns_404(self, auth_client, schema_with_fields):
        _, fields = schema_with_fields
        r = auth_client.post(_list_url(99999), {
            'condition_field':    fields['tipo'].pk,
            'condition_operator': 'eq',
            'condition_value':    'externo',
            'target_field':       fields['proveedor'].pk,
            'target_assertion':   'required',
        }, format='json')
        assert r.status_code == 404

    def test_is_empty_does_not_require_value(self, auth_client, schema_with_fields):
        template, fields = schema_with_fields
        r = auth_client.post(_list_url(template.pk), {
            'condition_field':    fields['tipo'].pk,
            'condition_operator': 'is_empty',
            'condition_value':    '',
            'target_field':       fields['proveedor'].pk,
            'target_assertion':   'must_be_empty',
        }, format='json')
        assert r.status_code == 201

    def test_eq_requires_value(self, auth_client, schema_with_fields):
        template, fields = schema_with_fields
        r = auth_client.post(_list_url(template.pk), {
            'condition_field':    fields['tipo'].pk,
            'condition_operator': 'eq',
            'condition_value':    '',
            'target_field':       fields['proveedor'].pk,
            'target_assertion':   'required',
        }, format='json')
        assert r.status_code == 400
        assert 'condition_value' in r.data

    def test_min_value_requires_param(self, auth_client, schema_with_fields):
        template, fields = schema_with_fields
        r = auth_client.post(_list_url(template.pk), {
            'condition_field':    fields['tiene_desc'].pk,
            'condition_operator': 'eq',
            'condition_value':    'true',
            'target_field':       fields['porcentaje'].pk,
            'target_assertion':   'min_value',
            'target_params':      {},   # missing 'min'
        }, format='json')
        assert r.status_code == 400
        assert 'target_params' in r.data

    def test_allowed_values_requires_non_empty_list(self, auth_client, schema_with_fields):
        template, fields = schema_with_fields
        r = auth_client.post(_list_url(template.pk), {
            'condition_field':    fields['tipo'].pk,
            'condition_operator': 'eq',
            'condition_value':    'externo',
            'target_field':       fields['proveedor'].pk,
            'target_assertion':   'allowed_values',
            'target_params':      {'values': []},
        }, format='json')
        assert r.status_code == 400

    def test_rejects_field_from_other_template(self, auth_client, schema_with_fields, user):
        from ingestion_engine.models import DatasetTemplate, TemplateField
        template_a, fields_a = schema_with_fields
        template_b = DatasetTemplate.objects.create(
            name='Other', table_name='other',
            target_table='other_staging', import_strategy='staging_merge',
            is_active=True, created_by=user,
        )
        foreign = TemplateField.objects.create(template=template_b, source_header='X', destination_field='x', field_type='string', order=1)
        r = auth_client.post(_list_url(template_a.pk), {
            'condition_field':    fields_a['tipo'].pk,
            'condition_operator': 'eq',
            'condition_value':    'externo',
            'target_field':       foreign.pk,
            'target_assertion':   'required',
        }, format='json')
        assert r.status_code == 400

class TestDetail:
    @pytest.fixture
    def existing_rule(self, schema_with_fields):
        from ingestion_engine.models import ConditionalRule
        template, fields = schema_with_fields
        return ConditionalRule.objects.create(
            template=template,
            condition_field=fields['tipo'], condition_operator='eq', condition_value='externo',
            target_field=fields['proveedor'], target_assertion='required',
            severity='error',
        )

    def test_patch_severity(self, auth_client, existing_rule):
        r = auth_client.patch(_detail_url(existing_rule.pk), {'severity': 'warning'}, format='json')
        assert r.status_code == 200
        assert r.data['severity'] == 'warning'

    def test_delete(self, auth_client, existing_rule):
        r = auth_client.delete(_detail_url(existing_rule.pk))
        assert r.status_code == 204
        from ingestion_engine.models import ConditionalRule
        assert not ConditionalRule.objects.filter(pk=existing_rule.pk).exists()

    def test_patch_unknown_returns_404(self, auth_client):
        r = auth_client.patch(_detail_url(99999), {'severity': 'warning'}, format='json')
        assert r.status_code == 404

class TestCascade:
    def test_deleting_target_field_cascades_to_rule(self, auth_client, schema_with_fields):
        from ingestion_engine.models import ConditionalRule
        template, fields = schema_with_fields
        rule = ConditionalRule.objects.create(
            template=template,
            condition_field=fields['tipo'], condition_operator='eq', condition_value='externo',
            target_field=fields['proveedor'], target_assertion='required',
        )
        fields['proveedor'].delete()
        assert not ConditionalRule.objects.filter(pk=rule.pk).exists()

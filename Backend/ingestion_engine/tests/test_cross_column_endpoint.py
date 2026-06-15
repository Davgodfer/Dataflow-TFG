"""
DB-backed integration tests for /api/ingestion/schemas/<id>/cross-rules/
and /api/ingestion/cross-rules/<id>/.
"""
import pytest
from django.contrib.auth import get_user_model
from rest_framework.test import APIClient

@pytest.fixture
def user(db):
    return get_user_model().objects.create_user(username='cc-tester', password='irrelevant')

@pytest.fixture
def auth_client(user) -> APIClient:
    client = APIClient()
    client.force_authenticate(user=user)
    return client

@pytest.fixture
def schema_with_fields(db, user):
    """A DatasetTemplate with three TemplateFields (no PostgreSQL provisioning)."""
    from ingestion_engine.models import DatasetTemplate, TemplateField

    template = DatasetTemplate.objects.create(
        name='CC Test', table_name='cc_test',
        target_table='cc_test_staging', import_strategy='staging_merge',
        is_active=True, created_by=user,
    )
    fields = {
        'fecha_inicio': TemplateField.objects.create(
            template=template, source_header='Inicio', destination_field='fecha_inicio',
            field_type='date', is_required=True, order=1,
        ),
        'fecha_fin': TemplateField.objects.create(
            template=template, source_header='Fin', destination_field='fecha_fin',
            field_type='date', is_required=True, order=2,
        ),
        'cantidad': TemplateField.objects.create(
            template=template, source_header='Cant', destination_field='cantidad',
            field_type='integer', is_required=False, order=3,
        ),
    }
    return template, fields

def _list_url(template_id):    return f'/api/ingestion/schemas/{template_id}/cross-rules/'
def _detail_url(rule_id):      return f'/api/ingestion/cross-rules/{rule_id}/'

# ── Auth ──────────────────────────────────────────────────────────────────────

class TestAuth:
    def test_unauthenticated_list_rejected(self, db, schema_with_fields):
        template, _ = schema_with_fields
        r = APIClient().get(_list_url(template.pk))
        assert r.status_code in (401, 403)

# ── List / Create ─────────────────────────────────────────────────────────────

class TestListCreate:
    def test_empty_list(self, auth_client, schema_with_fields):
        template, _ = schema_with_fields
        r = auth_client.get(_list_url(template.pk))
        assert r.status_code == 200
        assert r.data == []

    def test_create_valid_rule(self, auth_client, schema_with_fields):
        template, fields = schema_with_fields
        r = auth_client.post(_list_url(template.pk), {
            'field_a':  fields['fecha_inicio'].pk,
            'operator': 'lte',
            'field_b':  fields['fecha_fin'].pk,
            'severity': 'error',
            'custom_message': 'Inicio debe preceder al fin.',
        }, format='json')
        assert r.status_code == 201, r.data
        assert r.data['operator_symbol'] == '≤'
        assert r.data['field_a_name'] == 'fecha_inicio'
        assert r.data['field_b_name'] == 'fecha_fin'

    def test_create_rule_for_unknown_schema_404(self, auth_client, schema_with_fields):
        _, fields = schema_with_fields
        r = auth_client.post(_list_url(99999), {
            'field_a':  fields['fecha_inicio'].pk,
            'operator': 'lte',
            'field_b':  fields['fecha_fin'].pk,
        }, format='json')
        assert r.status_code == 404

    def test_create_rejects_same_field_on_both_sides(self, auth_client, schema_with_fields):
        template, fields = schema_with_fields
        r = auth_client.post(_list_url(template.pk), {
            'field_a':  fields['fecha_inicio'].pk,
            'operator': 'lt',
            'field_b':  fields['fecha_inicio'].pk,
        }, format='json')
        assert r.status_code == 400
        assert 'field_b' in r.data

    def test_create_rejects_field_from_other_template(self, auth_client, schema_with_fields, user):
        from ingestion_engine.models import DatasetTemplate, TemplateField
        template_a, fields_a = schema_with_fields
        template_b = DatasetTemplate.objects.create(
            name='Other', table_name='other', target_table='other_staging',
            import_strategy='staging_merge', is_active=True, created_by=user,
        )
        foreign_field = TemplateField.objects.create(
            template=template_b, source_header='X', destination_field='x',
            field_type='integer', order=1,
        )
        r = auth_client.post(_list_url(template_a.pk), {
            'field_a':  fields_a['fecha_inicio'].pk,
            'operator': 'lt',
            'field_b':  foreign_field.pk,
        }, format='json')
        assert r.status_code == 400

    def test_create_with_invalid_operator(self, auth_client, schema_with_fields):
        template, fields = schema_with_fields
        r = auth_client.post(_list_url(template.pk), {
            'field_a':  fields['fecha_inicio'].pk,
            'operator': 'wat',
            'field_b':  fields['fecha_fin'].pk,
        }, format='json')
        assert r.status_code == 400
        assert 'operator' in r.data

# ── Detail (PATCH/DELETE) ─────────────────────────────────────────────────────

class TestDetail:
    @pytest.fixture
    def existing_rule(self, schema_with_fields):
        from ingestion_engine.models import CrossColumnRule
        template, fields = schema_with_fields
        return CrossColumnRule.objects.create(
            template=template,
            field_a=fields['fecha_inicio'], operator='lte', field_b=fields['fecha_fin'],
            severity='error', is_active=True,
        )

    def test_patch_severity(self, auth_client, existing_rule):
        r = auth_client.patch(_detail_url(existing_rule.pk),
                              {'severity': 'warning'}, format='json')
        assert r.status_code == 200
        assert r.data['severity'] == 'warning'

    def test_patch_unknown_returns_404(self, auth_client):
        r = auth_client.patch(_detail_url(99999), {'severity': 'warning'}, format='json')
        assert r.status_code == 404

    def test_delete_rule(self, auth_client, existing_rule):
        r = auth_client.delete(_detail_url(existing_rule.pk))
        assert r.status_code == 204
        from ingestion_engine.models import CrossColumnRule
        assert not CrossColumnRule.objects.filter(pk=existing_rule.pk).exists()

# ── Cascade behaviour ─────────────────────────────────────────────────────────

class TestCascade:
    def test_deleting_referenced_field_cascades_to_rule(self, auth_client, schema_with_fields):
        from ingestion_engine.models import CrossColumnRule
        template, fields = schema_with_fields
        rule = CrossColumnRule.objects.create(
            template=template,
            field_a=fields['fecha_inicio'], operator='lte', field_b=fields['fecha_fin'],
        )
        # Deleting field_a must cascade-delete the cross-rule (FK on_delete=CASCADE).
        fields['fecha_inicio'].delete()
        assert not CrossColumnRule.objects.filter(pk=rule.pk).exists()

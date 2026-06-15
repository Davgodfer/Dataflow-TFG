"""
GET /api/ingestion/stats/          → StatsOverviewView
GET /api/ingestion/stats/timeline/ → StatsTimelineView
GET /api/ingestion/stats/errors/   → StatsErrorsView
"""
from datetime import timedelta

import pytest
from django.contrib.auth import get_user_model
from django.utils import timezone
from rest_framework.test import APIClient

from ingestion_engine.models.import_job import ImportJob
from ingestion_engine.models.import_error import ImportError as ImportErrorModel
from ingestion_engine.models.dataset_template import DatasetTemplate

User = get_user_model()

OVERVIEW_URL     = '/api/ingestion/stats/'
TIMELINE_URL     = '/api/ingestion/stats/timeline/'
ERRORS_URL       = '/api/ingestion/stats/errors/'
FIELD_ERRORS_URL = '/api/ingestion/stats/field-errors/'

@pytest.fixture
def user(db):
    return User.objects.create_user(username='stats_user', password='pass')

@pytest.fixture
def client_auth(user):
    c = APIClient()
    c.force_authenticate(user=user)
    return c

@pytest.fixture
def template(db):
    return DatasetTemplate.objects.create(name='Stats Template', table_name='stats_tbl')

@pytest.fixture
def make_job(user, template):
    def _make(status='completed', imported=10, error=2, duration=3.5, days_ago=1):
        job = ImportJob.objects.create(
            created_by=user,
            template=template,
            status=status,
            original_filename='f.csv',
            stored_file_path='/tmp/f.csv',
            column_mapping={},
            extra_params={},
            imported_rows=imported,
            error_rows=error,
            total_rows=(imported + error),
            duration_seconds=duration,
        )
        if days_ago:
            created = timezone.now() - timedelta(days=days_ago)
            ImportJob.objects.filter(pk=job.pk).update(created_at=created)
        return job
    return _make

# ── StatsOverviewView ─────────────────────────────────────────────────────────

@pytest.mark.django_db
class TestStatsOverview:

    def test_returns_200(self, client_auth):
        resp = client_auth.get(OVERVIEW_URL)
        assert resp.status_code == 200

    def test_counts_own_jobs(self, client_auth, make_job):
        make_job(status='completed', imported=100, error=5)
        make_job(status='completed', imported=50, error=0)
        make_job(status='failed', imported=0, error=10)

        resp = client_auth.get(OVERVIEW_URL)
        data = resp.data
        assert data['total_jobs'] == 3
        assert data['completed_jobs'] == 2
        assert data['failed_jobs'] == 1
        assert data['total_rows_imported'] == 150

    def test_avg_error_rate_computed(self, client_auth, make_job):
        make_job(imported=90, error=10)  # 10% error
        resp = client_auth.get(OVERVIEW_URL)
        assert resp.data['avg_error_rate_pct'] == 10.0

    def test_no_jobs_returns_zeros(self, client_auth):
        resp = client_auth.get(OVERVIEW_URL)
        data = resp.data
        assert data['total_jobs'] == 0
        assert data['total_rows_imported'] == 0
        assert data['avg_error_rate_pct'] == 0.0

    def test_other_user_jobs_not_visible(self, client_auth, template):
        other = User.objects.create_user(username='other_stats', password='pass')
        ImportJob.objects.create(
            created_by=other, template=template, status='completed',
            original_filename='f.csv', stored_file_path='/tmp/f.csv',
            column_mapping={}, extra_params={}, imported_rows=999,
        )
        resp = client_auth.get(OVERVIEW_URL)
        assert resp.data['total_jobs'] == 0

    def test_requires_auth(self):
        resp = APIClient().get(OVERVIEW_URL)
        assert resp.status_code == 401

# ── StatsTimelineView ─────────────────────────────────────────────────────────

@pytest.mark.django_db
class TestStatsTimeline:

    def test_returns_200(self, client_auth):
        resp = client_auth.get(TIMELINE_URL)
        assert resp.status_code == 200
        assert 'results' in resp.data
        assert 'period' in resp.data

    def test_default_period_is_day(self, client_auth):
        resp = client_auth.get(TIMELINE_URL)
        assert resp.data['period'] == 'day'

    def test_week_period_accepted(self, client_auth):
        resp = client_auth.get(TIMELINE_URL, {'period': 'week'})
        assert resp.data['period'] == 'week'

    def test_jobs_grouped_by_day(self, client_auth, make_job):
        make_job(days_ago=1)
        make_job(days_ago=1)
        make_job(days_ago=5)

        resp = client_auth.get(TIMELINE_URL, {'last': 30})
        results = resp.data['results']
        total_jobs = sum(r['jobs'] for r in results)
        assert total_jobs == 3

    def test_jobs_outside_window_excluded(self, client_auth, make_job):
        make_job(days_ago=1)
        make_job(days_ago=60)  # outside default 30-day window

        resp = client_auth.get(TIMELINE_URL, {'last': 30})
        total = sum(r['jobs'] for r in resp.data['results'])
        assert total == 1

# ── StatsErrorsView ───────────────────────────────────────────────────────────

@pytest.mark.django_db
class TestStatsErrors:

    def test_returns_200(self, client_auth):
        resp = client_auth.get(ERRORS_URL)
        assert resp.status_code == 200
        assert 'results' in resp.data

    def test_error_codes_counted(self, client_auth, make_job):
        job = make_job()
        ImportErrorModel.objects.create(
            job=job, row_number=2, column_name='col', raw_value='x',
            error_code='TYPE_MISMATCH', message='tipo incorrecto',
        )
        ImportErrorModel.objects.create(
            job=job, row_number=3, column_name='col', raw_value='y',
            error_code='TYPE_MISMATCH', message='tipo incorrecto',
        )
        ImportErrorModel.objects.create(
            job=job, row_number=4, column_name='col2', raw_value='z',
            error_code='REQUIRED_MISSING', message='obligatorio',
        )

        resp = client_auth.get(ERRORS_URL)
        results = {r['error_code']: r['count'] for r in resp.data['results']}
        assert results['TYPE_MISMATCH'] == 2
        assert results['REQUIRED_MISSING'] == 1

    def test_ordered_by_count_desc(self, client_auth, make_job):
        job = make_job()
        for _ in range(5):
            ImportErrorModel.objects.create(
                job=job, row_number=1, column_name='c', raw_value='v',
                error_code='TYPE_MISMATCH', message='m',
            )
        ImportErrorModel.objects.create(
            job=job, row_number=2, column_name='c', raw_value='v',
            error_code='REQUIRED_MISSING', message='m',
        )

        resp = client_auth.get(ERRORS_URL)
        codes = [r['error_code'] for r in resp.data['results']]
        assert codes[0] == 'TYPE_MISMATCH'

    def test_other_user_errors_not_visible(self, client_auth, template):
        other = User.objects.create_user(username='other_err', password='pass')
        other_job = ImportJob.objects.create(
            created_by=other, template=template, status='completed',
            original_filename='f.csv', stored_file_path='/tmp/f.csv',
            column_mapping={}, extra_params={},
        )
        ImportErrorModel.objects.create(
            job=other_job, row_number=2, column_name='c', raw_value='v',
            error_code='TYPE_MISMATCH', message='m',
        )

        resp = client_auth.get(ERRORS_URL)
        assert resp.data['results'] == []

@pytest.mark.django_db
class TestTemplateIdFilter:

    def test_overview_filtered_by_template(self, client_auth, user, template):
        template2 = DatasetTemplate.objects.create(name='Other Template', table_name='other_tbl')
        ImportJob.objects.create(
            created_by=user, template=template, status='completed',
            original_filename='f.csv', stored_file_path='/tmp/f.csv',
            column_mapping={}, extra_params={}, imported_rows=10,
        )
        ImportJob.objects.create(
            created_by=user, template=template2, status='completed',
            original_filename='g.csv', stored_file_path='/tmp/g.csv',
            column_mapping={}, extra_params={}, imported_rows=20,
        )

        resp = client_auth.get(OVERVIEW_URL, {'template_id': template.id})
        data = resp.data
        assert data['total_jobs'] == 1
        assert data['total_rows_imported'] == 10

    def test_timeline_filtered_by_template(self, client_auth, user, template):
        template2 = DatasetTemplate.objects.create(name='TL Template2', table_name='tl_tbl2')
        ImportJob.objects.create(
            created_by=user, template=template, status='completed',
            original_filename='f.csv', stored_file_path='/tmp/f.csv',
            column_mapping={}, extra_params={},
        )
        ImportJob.objects.create(
            created_by=user, template=template2, status='completed',
            original_filename='g.csv', stored_file_path='/tmp/g.csv',
            column_mapping={}, extra_params={},
        )

        resp = client_auth.get(TIMELINE_URL, {'template_id': template.id, 'last': 30})
        total = sum(r['jobs'] for r in resp.data['results'])
        assert total == 1

    def test_errors_filtered_by_template(self, client_auth, user, template):
        template2 = DatasetTemplate.objects.create(name='Err Template2', table_name='err_tbl2')
        job1 = ImportJob.objects.create(
            created_by=user, template=template, status='completed',
            original_filename='f.csv', stored_file_path='/tmp/f.csv',
            column_mapping={}, extra_params={},
        )
        job2 = ImportJob.objects.create(
            created_by=user, template=template2, status='completed',
            original_filename='g.csv', stored_file_path='/tmp/g.csv',
            column_mapping={}, extra_params={},
        )
        ImportErrorModel.objects.create(
            job=job1, row_number=2, column_name='col', raw_value='x',
            error_code='TYPE_MISMATCH', message='m',
        )
        ImportErrorModel.objects.create(
            job=job2, row_number=2, column_name='col', raw_value='y',
            error_code='REQUIRED_MISSING', message='m',
        )

        resp = client_auth.get(ERRORS_URL, {'template_id': template.id})
        codes = [r['error_code'] for r in resp.data['results']]
        assert 'TYPE_MISMATCH' in codes
        assert 'REQUIRED_MISSING' not in codes

@pytest.mark.django_db
class TestStatsFieldErrors:

    def test_returns_200(self, client_auth):
        resp = client_auth.get(FIELD_ERRORS_URL)
        assert resp.status_code == 200
        assert 'results' in resp.data
        assert 'date_from' in resp.data
        assert 'date_to' in resp.data

    def test_field_error_count_correct(self, client_auth, make_job):
        job = make_job()
        for _ in range(3):
            ImportErrorModel.objects.create(
                job=job, row_number=1, column_name='nombre', raw_value='x',
                error_code='REQUIRED_MISSING', message='m',
            )
        ImportErrorModel.objects.create(
            job=job, row_number=2, column_name='edad', raw_value='abc',
            error_code='TYPE_MISMATCH', message='m',
        )

        resp = client_auth.get(FIELD_ERRORS_URL)
        by_field = {r['field_name']: r['count'] for r in resp.data['results']}
        assert by_field['nombre'] == 3
        assert by_field['edad'] == 1

    def test_ordered_by_count_desc(self, client_auth, make_job):
        job = make_job()
        for _ in range(5):
            ImportErrorModel.objects.create(
                job=job, row_number=1, column_name='campo_a', raw_value='x',
                error_code='TYPE_MISMATCH', message='m',
            )
        ImportErrorModel.objects.create(
            job=job, row_number=2, column_name='campo_b', raw_value='y',
            error_code='REQUIRED_MISSING', message='m',
        )

        resp = client_auth.get(FIELD_ERRORS_URL)
        fields = [r['field_name'] for r in resp.data['results']]
        assert fields[0] == 'campo_a'

    def test_filtered_by_template(self, client_auth, user, template):
        template2 = DatasetTemplate.objects.create(name='FE Template2', table_name='fe_tbl2')
        job1 = ImportJob.objects.create(
            created_by=user, template=template, status='completed',
            original_filename='f.csv', stored_file_path='/tmp/f.csv',
            column_mapping={}, extra_params={},
        )
        job2 = ImportJob.objects.create(
            created_by=user, template=template2, status='completed',
            original_filename='g.csv', stored_file_path='/tmp/g.csv',
            column_mapping={}, extra_params={},
        )
        ImportErrorModel.objects.create(
            job=job1, row_number=1, column_name='campo_t1', raw_value='x',
            error_code='TYPE_MISMATCH', message='m',
        )
        ImportErrorModel.objects.create(
            job=job2, row_number=1, column_name='campo_t2', raw_value='y',
            error_code='REQUIRED_MISSING', message='m',
        )

        resp = client_auth.get(FIELD_ERRORS_URL, {'template_id': template.id})
        fields = [r['field_name'] for r in resp.data['results']]
        assert 'campo_t1' in fields
        assert 'campo_t2' not in fields

    def test_excludes_empty_column_name(self, client_auth, make_job):
        job = make_job()
        ImportErrorModel.objects.create(
            job=job, row_number=1, column_name='', raw_value='x',
            error_code='UNKNOWN', message='sin campo',
        )
        ImportErrorModel.objects.create(
            job=job, row_number=2, column_name='campo_real', raw_value='y',
            error_code='TYPE_MISMATCH', message='m',
        )

        resp = client_auth.get(FIELD_ERRORS_URL)
        fields = [r['field_name'] for r in resp.data['results']]
        assert '' not in fields
        assert 'campo_real' in fields

    def test_requires_auth(self):
        resp = APIClient().get(FIELD_ERRORS_URL)
        assert resp.status_code == 401

    def test_other_user_errors_not_visible(self, client_auth, template):
        other = User.objects.create_user(username='other_fe', password='pass')
        other_job = ImportJob.objects.create(
            created_by=other, template=template, status='completed',
            original_filename='f.csv', stored_file_path='/tmp/f.csv',
            column_mapping={}, extra_params={},
        )
        ImportErrorModel.objects.create(
            job=other_job, row_number=1, column_name='campo_otro', raw_value='x',
            error_code='TYPE_MISMATCH', message='m',
        )

        resp = client_auth.get(FIELD_ERRORS_URL)
        assert resp.data['results'] == []

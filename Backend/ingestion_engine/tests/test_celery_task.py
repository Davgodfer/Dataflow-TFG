"""Tests for Celery async import task and the updated JobCreateView (202 flow)."""
from unittest.mock import MagicMock, patch
import pytest
from django.conf import settings
from django.contrib.auth import get_user_model

from ingestion_engine.tasks import run_import_job, cleanup_staging_task

User = get_user_model()

# ── Unit: task function ───────────────────────────────────────────────────────

@pytest.mark.django_db
class TestRunImportJobTask:

    def test_task_calls_executor_with_job(self):
        """run_import_job fetches the job and calls ImportExecutor.execute(dry_run=False)."""
        fake_result = MagicMock(
            status='completed', imported_rows=10, error_rows=0
        )
        with (
            patch('ingestion_engine.tasks.ImportJob.objects.get') as mock_get,
            patch('ingestion_engine.tasks.ImportExecutor') as MockExecutor,
        ):
            mock_job = MagicMock()
            mock_get.return_value = mock_job
            MockExecutor.return_value.execute.return_value = fake_result

            result = run_import_job('fake-uuid-1234')

        mock_get.assert_called_once_with(id='fake-uuid-1234')
        MockExecutor.return_value.execute.assert_called_once_with(mock_job, dry_run=False)
        assert result['status'] == 'completed'
        assert result['imported_rows'] == 10

    def test_task_raises_if_job_not_found(self):
        """run_import_job re-raises DoesNotExist so Celery marks the task FAILURE."""
        from ingestion_engine.models.import_job import ImportJob
        with patch(
            'ingestion_engine.tasks.ImportJob.objects.get',
            side_effect=ImportJob.DoesNotExist,
        ):
            with pytest.raises(ImportJob.DoesNotExist):
                run_import_job('nonexistent-uuid')

    def test_task_propagates_executor_exception(self):
        """If execute() raises, the task re-raises (job is already failed in DB)."""
        with (
            patch('ingestion_engine.tasks.ImportJob.objects.get'),
            patch(
                'ingestion_engine.tasks.ImportExecutor',
                return_value=MagicMock(execute=MagicMock(side_effect=RuntimeError('disk full'))),
            ),
        ):
            with pytest.raises(RuntimeError, match='disk full'):
                run_import_job('some-uuid')

# ── Integration: JobCreateView POST dry_run=False → 202 ──────────────────────

@pytest.mark.django_db
class TestJobCreateViewAsync:

    @pytest.fixture
    def api_client_auth(self):
        from rest_framework.test import APIClient
        user = User.objects.create_user(username='tester3', password='pass')
        client = APIClient()
        client.force_authenticate(user=user)
        return client, user

    def _make_job(self, user, status='previewing'):
        """Create a minimal ImportJob with a template for testing."""
        from ingestion_engine.models.import_job import ImportJob
        from ingestion_engine.models.dataset_template import DatasetTemplate

        template = DatasetTemplate.objects.create(
            name='Test Template async',
            table_name='test_async',
        )
        return ImportJob.objects.create(
            created_by=user,
            status=status,
            template=template,
            column_mapping={},
            extra_params={},
            original_filename='test.csv',
            stored_file_path='/tmp/test.csv',
        )

    def test_dry_run_false_returns_202_and_enqueues(self, api_client_auth):
        """POST with dry_run=False enqueues the task and returns 202."""
        client, user = api_client_auth
        job = self._make_job(user)

        with patch('ingestion_engine.api.views.jobs.run_import_job') as mock_task:
            mock_task.delay = MagicMock()
            resp = client.post('/api/ingestion/jobs/', {
                'job_id': str(job.id),
                'column_mapping': {},
                'extra_params': {'dry_run': False},
            }, format='json')

        assert resp.status_code == 202
        assert resp.data['status'] == 'queued'
        assert resp.data['job_id'] == str(job.id)
        mock_task.delay.assert_called_once_with(str(job.id))

    def test_dry_run_true_returns_200_synchronously(self, api_client_auth):
        """POST with dry_run=True executes synchronously and returns 200."""
        client, user = api_client_auth
        job = self._make_job(user)

        fake_result = MagicMock(
            job_id=str(job.id), status='previewing',
            imported_rows=0, error_rows=0, skipped_rows=0,
            duration_seconds=0.1, merge_executed=False,
            message='OK', errors=[], validation_summary=None,
            post_validation=None,
        )
        with patch('ingestion_engine.api.views.jobs.ImportExecutor') as MockExec:
            MockExec.return_value.execute.return_value = fake_result
            resp = client.post('/api/ingestion/jobs/', {
                'job_id': str(job.id),
                'column_mapping': {},
                'extra_params': {'dry_run': True},
            }, format='json')

        assert resp.status_code == 200
        assert resp.data['status'] == 'previewing'
        MockExec.return_value.execute.assert_called_once_with(job, dry_run=True)

    def test_already_importing_returns_400(self, api_client_auth):
        """A job already in 'importing' status cannot be restarted."""
        client, user = api_client_auth
        job = self._make_job(user, status='importing')

        resp = client.post('/api/ingestion/jobs/', {
            'job_id': str(job.id),
            'column_mapping': {},
            'extra_params': {},
        }, format='json')

        assert resp.status_code == 400
        assert 'status' in resp.data['error']

class TestCleanupStagingTask:

    def test_task_calls_perform_cleanup_with_default_days(self):
        """Sin argumento, la task usa days=30."""
        fake = {'jobs_processed': 2, 'rows_deleted': 50, 'tables_skipped': 0,
                'dry_run': False, 'details': []}
        with patch('ingestion_engine.tasks.perform_cleanup', return_value=fake) as mock_cleanup:
            result = cleanup_staging_task()

        mock_cleanup.assert_called_once_with(days=30, dry_run=False)
        assert result == fake

    def test_task_passes_custom_days(self):
        """El parámetro days se propaga a perform_cleanup."""
        fake = {'jobs_processed': 0, 'rows_deleted': 0, 'tables_skipped': 0,
                'dry_run': False, 'details': []}
        with patch('ingestion_engine.tasks.perform_cleanup', return_value=fake) as mock_cleanup:
            cleanup_staging_task(days=7)

        mock_cleanup.assert_called_once_with(days=7, dry_run=False)

    def test_task_retries_on_exception(self):
        """Si perform_cleanup lanza, la task hace retry (Celery levanta Retry)."""
        from celery.exceptions import Retry
        with patch(
            'ingestion_engine.tasks.perform_cleanup',
            side_effect=RuntimeError('DB caída'),
        ):
            with pytest.raises((Retry, RuntimeError)):
                # En modo eager, retry se propaga como excepción.
                # En modo normal, Celery captura y reintenta.
                cleanup_staging_task()

class TestBeatSchedule:

    def test_cleanup_task_registered_in_beat_schedule(self):
        """El schedule de Celery beat incluye la task de limpieza nocturna."""
        schedule = settings.CELERY_BEAT_SCHEDULE
        assert 'cleanup-staging-nightly' in schedule
        entry = schedule['cleanup-staging-nightly']
        assert entry['task'] == 'ingestion_engine.cleanup_staging_task'
        assert entry['kwargs'] == {'days': 30}

    def test_cleanup_task_scheduled_at_3am(self):
        """La tarea está programada a las 03:00."""
        from celery.schedules import crontab
        entry = settings.CELERY_BEAT_SCHEDULE['cleanup-staging-nightly']
        assert isinstance(entry['schedule'], crontab)
        assert entry['schedule'].hour == {3}
        assert entry['schedule'].minute == {0}

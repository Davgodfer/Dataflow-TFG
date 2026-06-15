from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status, permissions

from ...models.import_job import ImportJob
from ...services.import_executor import ImportExecutor
from ...tasks import run_import_job

class JobCreateView(APIView):
    """
    POST /api/ingestion/jobs/

    Executes (or dry-runs) the import for a previously-created ImportJob.

    dry_run=True  → synchronous validation preview (Step 3 of wizard).
                    Returns full errors + validation_summary in the response body.
                    Frontend polls GET /jobs/{id}/ for status updates.

    Request body:
        {
          "job_id": "uuid",
          "column_mapping": { "PartNumber": "part_number", ... },
          "extra_params": { "programa": "LTA", "dry_run": true, ... }
        }
"""
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request):
        job_id = request.data.get('job_id')
        column_mapping = request.data.get('column_mapping', {})
        extra_params = request.data.get('extra_params', {})

        if not job_id:
            return Response(
                {'error': 'job_id is required.'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            job = ImportJob.objects.get(id=job_id, created_by=request.user)
        except ImportJob.DoesNotExist:
            return Response(
                {'error': 'Job not found.'},
                status=status.HTTP_404_NOT_FOUND,
            )

        if job.status not in ('pending', 'previewing'):
            return Response(
                {'error': f'Job is in status "{job.status}" and cannot be restarted.'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        if not job.template_id:
            return Response(
                {'error': 'Job has no template assigned. Select a template first.'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        # Merge extra_params from upload-preview with those from the request
        dry_run = extra_params.pop('dry_run', False)
        merged_params = {**job.extra_params, **extra_params}
        job.column_mapping = column_mapping
        job.extra_params = merged_params
        job.save(update_fields=['column_mapping', 'extra_params'])

        # ── Validation preview (dry_run) stays synchronous ────────────────────
        # Step 3 of the wizard waits for this response to display validation errors.
        if dry_run:
            executor = ImportExecutor()
            try:
                result = executor.execute(job, dry_run=True)
            except Exception as e:
                return Response(
                    {'error': str(e), 'job_id': str(job.id), 'status': 'failed'},
                    status=status.HTTP_500_INTERNAL_SERVER_ERROR,
                )
            return Response(self._build_result_response(result))

        # Step 4: enqueue task, return 202 immediately.
        # Frontend polls GET /api/ingestion/jobs/{id}/ for status updates.
        run_import_job.delay(str(job.id))
        return Response(
            {'job_id': str(job.id), 'status': 'queued'},
            status=status.HTTP_202_ACCEPTED,
        )

    @staticmethod
    def _build_result_response(result) -> dict:
        errors_data = []
        if result.errors:
            errors_data = [
                {
                    'row_number': e.row_number,
                    'column_name': e.column_name,
                    'raw_value': e.raw_value,
                    'error_code': e.error_code,
                    'message': e.message,
                    'severity': e.severity,
                }
                for e in result.errors[:200]
            ]

        summary_data = None
        if result.validation_summary:
            vs = result.validation_summary
            summary_data = {
                'total_rows': vs.total_rows,
                'valid_rows': vs.valid_rows,
                'error_rows': vs.error_rows,
                'warning_rows': vs.warning_rows,
                'error_rate_pct': vs.error_rate_pct,
                'errors_by_type': vs.errors_by_type,
                'errors_by_column': vs.errors_by_column,
            }

        post_validation_data = None
        if result.post_validation:
            pv = result.post_validation
            post_validation_data = {
                'has_violations': pv.has_violations,
                'total_affected': pv.total_affected,
                'violations': [
                    {
                        'field': v.field,
                        'rule_type': v.rule_type,
                        'affected_count': v.affected_count,
                        'sample_values': v.sample_values,
                    }
                    for v in pv.violations
                ],
            }

        return {
            'job_id': result.job_id,
            'status': result.status,
            'imported_rows': result.imported_rows,
            'error_rows': result.error_rows,
            'skipped_rows': result.skipped_rows,
            'duration_seconds': result.duration_seconds,
            'merge_executed': result.merge_executed,
            'message': result.message,
            'errors': errors_data,
            'validation_summary': summary_data,
            'post_validation': post_validation_data,
        }

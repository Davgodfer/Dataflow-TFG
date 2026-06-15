from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status, permissions

from ...models.import_job import ImportJob
from ...models.import_error import ImportError as ImportErrorModel


class JobDetailView(APIView):
    """
    GET /api/ingestion/jobs/<uuid>/

    Returns full job status, stats, and up to 100 row-level errors.
    """
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request, pk):
        try:
            job = ImportJob.objects.select_related('template').get(
                id=pk, created_by=request.user,
            )
        except ImportJob.DoesNotExist:
            return Response({'error': 'Not found.'}, status=status.HTTP_404_NOT_FOUND)

        errors = ImportErrorModel.objects.filter(job=job).order_by('row_number')[:100]
        error_data = [
            {
                'row_number': e.row_number,
                'column_name': e.column_name,
                'raw_value': e.raw_value,
                'error_code': e.error_code,
                'message': e.message,
                'severity': e.severity,
            }
            for e in errors
        ]

        return Response({
            'id': str(job.id),
            'status': job.status,
            'status_message': job.status_message,
            'original_filename': job.original_filename,
            'file_size_kb': job.file_size_kb,
            'template': {
                'id': job.template_id,
                'name': job.template.name if job.template else None,
            },
            'column_mapping': job.column_mapping,
            'total_rows': job.total_rows,
            'imported_rows': job.imported_rows,
            'error_rows': job.error_rows,
            'skipped_rows': job.skipped_rows,
            'duration_seconds': job.duration_seconds,
            'created_at': job.created_at.isoformat() if job.created_at else None,
            'completed_at': job.completed_at.isoformat() if job.completed_at else None,
            'errors': error_data,
        })

from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import permissions

from ...models.import_job import ImportJob


class ImportHistoryView(APIView):
    """
    GET /api/ingestion/history/?page=1&page_size=20&status=completed&template_id=1

    Paginated import history. Superusers see all users; others see only their own.
    """
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        qs = ImportJob.objects.select_related('template', 'created_by')
        if not request.user.is_superuser:
            qs = qs.filter(created_by=request.user)

        # Filters
        status_filter = request.query_params.get('status')
        template_filter = request.query_params.get('template_id')
        if status_filter:
            qs = qs.filter(status=status_filter)
        if template_filter:
            qs = qs.filter(template_id=template_filter)

        qs = qs.order_by('-created_at')

        # Pagination
        page = max(int(request.query_params.get('page', 1)), 1)
        page_size = min(int(request.query_params.get('page_size', 20)), 100)
        offset = (page - 1) * page_size
        total = qs.count()
        jobs = qs[offset:offset + page_size]

        results = [
            {
                'id': str(j.id),
                'original_filename': j.original_filename,
                'template_name': j.template.name if j.template else None,
                'status': j.status,
                'imported_rows': j.imported_rows,
                'error_rows': j.error_rows,
                'duration_seconds': j.duration_seconds,
                'created_by': j.created_by.username if j.created_by else None,
                'created_at': j.created_at.isoformat() if j.created_at else None,
                'completed_at': j.completed_at.isoformat() if j.completed_at else None,
            }
            for j in jobs
        ]

        return Response({
            'total': total,
            'page': page,
            'page_size': page_size,
            'total_pages': max((total + page_size - 1) // page_size, 1),
            'results': results,
        })

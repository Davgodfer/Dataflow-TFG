"""
JobLinkSchemaView
=================
PATCH /api/ingestion/jobs/<job_id>/link/

Links an existing upload job to a schema (DatasetTemplate) and saves the
column mapping. Used by the "file-first" wizard when the user selects an
existing schema in Step 1 (rather than creating a new one).

Body:
    {
        "template_id": 3,
        "column_mapping": { "Part Number": "part_number", ... }
    }
"""
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status, permissions

from ...models.import_job import ImportJob


class JobLinkSchemaView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def patch(self, request, job_id):
        template_id   = request.data.get('template_id')
        column_mapping = request.data.get('column_mapping', {})

        if not template_id:
            return Response(
                {'error': 'template_id is required.'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            job = ImportJob.objects.get(id=job_id, created_by=request.user)
        except ImportJob.DoesNotExist:
            return Response({'error': 'Job not found.'}, status=status.HTTP_404_NOT_FOUND)

        job.template_id    = template_id
        job.column_mapping = column_mapping
        job.save(update_fields=['template', 'column_mapping'])

        return Response({'ok': True, 'job_id': str(job.id), 'template_id': template_id})

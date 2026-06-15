"""
POST /api/ingestion/jobs/{job_id}/post-validate/

Runs post-import validation rules against the active table for the template
associated with the given job. Can be called manually after a completed import.

The same logic is also triggered automatically by ImportExecutor when the
template has active post-import rules.
"""
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status, permissions

from ...models.import_job import ImportJob
from ...services.post_import_validator import PostImportValidator
from ...services.import_executor import ImportExecutor


class PostValidateView(APIView):
    """
    POST /api/ingestion/jobs/{job_id}/post-validate/

    Triggers post-import validation (unique_table, ref_integrity) for the
    active table linked to the given job's template.

    Returns:
        {
          "has_violations": bool,
          "total_affected": int,
          "violations": [
            {
              "field": "estado",
              "rule_type": "unique_table",
              "affected_count": 5,
              "sample_values": ["BORRADOR", "REVISION"]
            },
            ...
          ]
        }
    """
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request, job_id):
        try:
            job = ImportJob.objects.select_related('template').get(
                id=job_id, created_by=request.user
            )
        except ImportJob.DoesNotExist:
            return Response({'error': 'Job no encontrado.'}, status=status.HTTP_404_NOT_FOUND)

        if not job.template_id:
            return Response(
                {'error': 'El job no tiene un esquema asignado.'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        if not job.template.table_name:
            return Response(
                {'error': 'La validación post-importación solo está disponible para esquemas dinámicos.'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        db_params = ImportExecutor._build_db_params()
        validator = PostImportValidator()
        result = validator.validate(job.template, db_params)

        violations_data = [
            {
                'field': v.field,
                'rule_type': v.rule_type,
                'affected_count': v.affected_count,
                'sample_values': v.sample_values,
            }
            for v in result.violations
        ]

        return Response({
            'has_violations': result.has_violations,
            'total_affected': result.total_affected,
            'violations': violations_data,
        })

from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status, permissions

from ...services.header_detection import HeaderDetectionService
from ...services.file_storage import FileStorageService
from ...services.column_type_detector import ColumnTypeDetector
from ...models.import_job import ImportJob
from ...models.template_field import TemplateField


class UploadPreviewView(APIView):
    """
    POST /api/ingestion/upload-preview/

    Multipart form data:
        file:        The Excel/CSV/TXT file
        template_id: (optional) int - uses template fields as header scoring hints

    Response 200:
        {
          "job_id": "uuid",
          "detected_headers": [...],
          "preview_rows": [{...}, ...],
          "sheet_name": "Hoja1",
          "header_row_index": 0,
          "total_rows_estimate": 4500,
          "file_type": "excel",
          "warnings": [...]
        }
    """
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request):
        file_obj = request.FILES.get('file')
        if not file_obj:
            return Response(
                {'error': 'No file provided.'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        storage = FileStorageService()
        try:
            abs_path, rel_path = storage.save(file_obj)
        except Exception as e:
            return Response({'error': str(e)}, status=status.HTTP_400_BAD_REQUEST)

        # Safely coerce template_id — FormData sends JS undefined as the string "undefined"
        raw_tid = request.data.get('template_id')
        try:
            template_id = int(raw_tid) if raw_tid not in (None, '', 'undefined', 'null') else None
        except (ValueError, TypeError):
            template_id = None

        job = ImportJob.objects.create(
            template_id=template_id,
            original_filename=file_obj.name,
            file_size_kb=round(file_obj.size / 1024, 2),
            file_extension=file_obj.name.rsplit('.', 1)[-1].lower() if '.' in file_obj.name else '',
            stored_file_path=rel_path,
            status='pending',
            created_by=request.user,
        )

        # Use template fields as hints for header scoring
        hints = None
        if template_id:
            hints = list(
                TemplateField.objects
                .filter(template_id=template_id)
                .values_list('source_header', flat=True)
            )

        detector = HeaderDetectionService()
        try:
            preview = detector.detect(abs_path, required_hints=hints)
        except Exception as e:
            job.status = 'failed'
            job.status_message = str(e)
            job.save()
            return Response({'error': str(e)}, status=status.HTTP_422_UNPROCESSABLE_ENTITY)

        job.extra_params = {
            'sheet_name': preview.sheet_name,
            'header_row_index': preview.header_row_index,
            'file_type': preview.file_type,
        }
        job.status = 'previewing'
        job.save()

        # Infer column types from preview sample (best-effort, never blocks upload)
        try:
            type_hints = ColumnTypeDetector().detect_types(
                preview.detected_headers,
                preview.preview_rows,
            )
        except Exception:
            type_hints = {h: 'string' for h in preview.detected_headers}

        return Response({
            'job_id': str(job.id),
            'detected_headers': preview.detected_headers,
            'preview_rows': preview.preview_rows,
            'sheet_name': preview.sheet_name,
            'header_row_index': preview.header_row_index,
            'total_rows_estimate': preview.total_rows_estimate,
            'file_type': preview.file_type,
            'warnings': preview.warnings,
            'type_hints': type_hints,
        })

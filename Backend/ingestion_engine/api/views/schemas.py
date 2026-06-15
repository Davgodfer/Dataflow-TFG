"""
SchemaCreateView
================
POST /api/ingestion/schemas/
    Create a user-defined schema: DatasetTemplate + TemplateField records
    + provisions the 3 PostgreSQL tables + merge stored procedure.

GET /api/ingestion/schemas/
    List all templates that have a table_name (user-defined dynamic schemas).
"""
import re

from django.db import connection
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status, permissions

from ...models.dataset_template import DatasetTemplate
from ...models.template_field import TemplateField
from ...services.table_provisioning import TableProvisioningService

_VALID_TABLE_NAME_RE = re.compile(r'^[a-z][a-z0-9_]{0,62}$')

FIELD_TYPE_CHOICES = {choice[0] for choice in TemplateField.FIELD_TYPES}


class SchemaListCreateView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        """List all user-defined (dynamic) schemas."""
        schemas = DatasetTemplate.objects.exclude(table_name='').filter(is_active=True)
        data = [
            {
                'id': s.id,
                'name': s.name,
                'description': s.description,
                'table_name': s.table_name,
                'key_columns': s.key_columns,
                'field_count': s.fields.count(),
                'created_at': s.created_at.isoformat() if s.created_at else None,
            }
            for s in schemas
        ]
        return Response(data)

    def post(self, request):
        """
        Create a user-defined schema and provision the 3 tables + merge procedure.

        Expected body:
        {
            "name": "Mi Dataset",
            "description": "...",               (optional)
            "table_name": "mi_dataset",
            "fields": [
                {
                    "name": "codigo",
                    "type": "string",
                    "required": true,
                    "is_key": true,
                    "order": 1
                },
                ...
            ]
        }
        """
        data = request.data
        errors = {}

        # --- Validate required top-level fields ---
        name = (data.get('name') or '').strip()
        table_name = (data.get('table_name') or '').strip().lower()
        fields_data = data.get('fields', [])

        if not name:
            errors['name'] = 'Este campo es obligatorio.'
        if not table_name:
            errors['table_name'] = 'Este campo es obligatorio.'
        elif not _VALID_TABLE_NAME_RE.match(table_name):
            errors['table_name'] = (
                'Solo letras minúsculas, números y guiones bajos. '
                'Debe empezar por letra. Máximo 63 caracteres.'
            )
        elif DatasetTemplate.objects.filter(table_name=table_name).exists():
            errors['table_name'] = f"Ya existe un esquema con table_name='{table_name}'."

        if not fields_data:
            errors['fields'] = 'Debe definir al menos una columna.'

        # --- Validate each field definition ---
        field_errors = []
        has_key = False
        for i, f in enumerate(fields_data):
            fe = {}
            fname = (f.get('name') or '').strip()
            ftype = (f.get('type') or '').strip()
            if not fname:
                fe['name'] = 'Nombre de columna requerido.'
            if ftype not in FIELD_TYPE_CHOICES:
                fe['type'] = f"Tipo inválido. Opciones: {', '.join(sorted(FIELD_TYPE_CHOICES))}."
            if f.get('is_key'):
                has_key = True
            field_errors.append(fe)

        if not has_key:
            errors['fields'] = 'Al menos una columna debe ser marcada como clave (is_key=true).'

        if errors or any(field_errors):
            return Response(
                {'errors': errors, 'field_errors': field_errors},
                status=status.HTTP_400_BAD_REQUEST,
            )

        # --- Create DatasetTemplate ---
        key_column_names = [
            (f.get('name') or '').strip()
            for f in fields_data
            if f.get('is_key')
        ]

        template = DatasetTemplate.objects.create(
            name=name,
            description=data.get('description', ''),
            table_name=table_name,
            target_table=f"{table_name}_staging",
            import_strategy='staging_merge',
            key_columns=key_column_names,
            created_by=request.user,
            is_active=True,
        )

        # --- Create TemplateField records ---
        # Fields can have 'source_header' (original file header) separate from 'name' (dest field).
        # When source_header is absent, falls back to 'name' (legacy behaviour).
        column_mapping = {}  # { source_header → destination_field }
        for i, f in enumerate(fields_data):
            fname = (f.get('name') or '').strip()
            src   = (f.get('source_header') or fname).strip()
            TemplateField.objects.create(
                template=template,
                source_header=src,
                destination_field=fname,
                field_type=f.get('type', 'string'),
                is_required=bool(f.get('required', False)),
                is_key=bool(f.get('is_key', False)),
                order=f.get('order', i + 1),
            )
            if src and fname:
                column_mapping[src] = fname

        # --- Provision 3 tables + merge procedure ---
        try:
            provisioner = TableProvisioningService()
            result = provisioner.provision(template)
        except Exception as e:
            # Rollback template if provisioning fails
            template.delete()
            return Response(
                {'error': f'Error al crear las tablas en PostgreSQL: {str(e)}'},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )

        # --- Link upload job to this template (optional, for file-first flow) ---
        job_id = (data.get('job_id') or '').strip()
        if job_id:
            from ...models.import_job import ImportJob
            try:
                job = ImportJob.objects.get(id=job_id, created_by=request.user)
                job.template = template
                job.column_mapping = column_mapping
                job.save(update_fields=['template', 'column_mapping'])
            except (ImportJob.DoesNotExist, Exception):
                pass  # job not found or UUID invalid — non-fatal

        return Response(
            {
                'schema_id': template.id,
                'name': template.name,
                'table_name': template.table_name,
                'tables_created': result['tables_created'],
                'procedure_created': result['procedure_created'],
                'field_count': template.fields.count(),
                'column_mapping': column_mapping,
            },
            status=status.HTTP_201_CREATED,
        )


class SchemaDetailView(APIView):
    """
    DELETE /api/ingestion/schemas/<pk>/
        Drop the 3 PostgreSQL tables, merge procedure, and DatasetTemplate record.
    """
    permission_classes = [permissions.IsAuthenticated]

    def delete(self, request, pk):
        try:
            template = DatasetTemplate.objects.get(pk=pk, is_active=True)
        except DatasetTemplate.DoesNotExist:
            return Response({'error': 'Schema not found.'}, status=status.HTTP_404_NOT_FOUND)

        table_name = template.table_name
        if not table_name:
            return Response(
                {'error': 'Cannot delete a legacy (non-dynamic) schema via this endpoint.'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        # Drop procedure and the 3 tables (IF EXISTS — safe even if partially created)
        try:
            with connection.cursor() as cur:
                cur.execute(f'DROP PROCEDURE IF EXISTS merge_{table_name}()')
                cur.execute(f'DROP TABLE IF EXISTS "{table_name}_staging"')
                cur.execute(f'DROP TABLE IF EXISTS "{table_name}_historico"')
                cur.execute(f'DROP TABLE IF EXISTS "{table_name}"')
        except Exception as e:
            return Response(
                {'error': f'Error dropping PostgreSQL objects: {str(e)}'},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )

        template.delete()  # also deletes TemplateField records (CASCADE)
        return Response(status=status.HTTP_204_NO_CONTENT)

"""
TableDataView
=============
GET /api/ingestion/tables/
    List all user-defined tables with row counts.

GET /api/ingestion/tables/<table_name>/data/?view=active&page=1&page_size=50
    Return paginated rows from one of the 3 table variants.
    view: "active" (default) | "staging" | "historico"

POST /api/ingestion/tables/<table_name>/kpi/
    Aggregate data from a table with filters and optional grouping.
    See TableKpiView for full request/response spec.
"""
from datetime import date, timedelta

from django.db import connection, OperationalError, ProgrammingError

from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status, permissions

from ...models.dataset_template import DatasetTemplate


def _get_known_table_names():
    """Whitelist: only table_names registered in DatasetTemplate."""
    return set(
        DatasetTemplate.objects.exclude(table_name='')
        .values_list('table_name', flat=True)
    )


def _safe_row_count(cursor, table: str) -> int:
    try:
        cursor.execute(f'SELECT COUNT(*) FROM "{table}";')
        return cursor.fetchone()[0]
    except (OperationalError, ProgrammingError):
        return -1  # table may not exist yet


class TableListView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        """List all user-defined schemas with row counts for each table variant."""
        schemas = DatasetTemplate.objects.exclude(table_name='').filter(is_active=True)
        result = []
        with connection.cursor() as cur:
            for s in schemas:
                tn = s.table_name
                result.append({
                    'table_name': tn,
                    'schema_name': s.name,
                    'schema_id': s.id,
                    'key_columns': s.key_columns,
                    'row_count_active':   _safe_row_count(cur, tn),
                    'row_count_staging':  _safe_row_count(cur, f"{tn}_staging"),
                    'row_count_historico': _safe_row_count(cur, f"{tn}_historico"),
                    'fields': [
                        {
                            'name': f.destination_field,
                            'type': f.field_type,
                            'is_key': f.is_key,
                        }
                        for f in s.fields.order_by('order')
                    ],
                })
        return Response(result)


class TableDataView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    VIEW_SUFFIXES = {
        'active':    '',
        'staging':   '_staging',
        'historico': '_historico',
    }

    def get(self, request, table_name):
        # Security: validate table_name is in whitelist
        known = _get_known_table_names()
        if table_name not in known:
            return Response(
                {'error': f"No se encontró el esquema '{table_name}'."},
                status=status.HTTP_404_NOT_FOUND,
            )

        view = request.query_params.get('view', 'active')
        if view not in self.VIEW_SUFFIXES:
            return Response(
                {'error': f"'view' debe ser uno de: {', '.join(self.VIEW_SUFFIXES)}."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            page      = max(int(request.query_params.get('page', 1)), 1)
            page_size = min(int(request.query_params.get('page_size', 50)), 200)
        except (ValueError, TypeError):
            return Response({'error': 'page y page_size deben ser enteros.'}, status=400)

        physical_table = f"{table_name}{self.VIEW_SUFFIXES[view]}"
        offset = (page - 1) * page_size

        try:
            with connection.cursor() as cur:
                # Total count
                cur.execute(f'SELECT COUNT(*) FROM "{physical_table}";')
                total = cur.fetchone()[0]

                # Paginated rows
                cur.execute(
                    f'SELECT * FROM "{physical_table}" ORDER BY id LIMIT %s OFFSET %s;',
                    [page_size, offset],
                )
                columns = [desc[0] for desc in cur.description]
                rows = [list(row) for row in cur.fetchall()]

        except (OperationalError, ProgrammingError) as e:
            return Response(
                {'error': f"Error al consultar la tabla '{physical_table}': {str(e)}"},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )

        return Response({
            'table_name':     physical_table,
            'view':           view,
            'columns':        columns,
            'rows':           rows,
            'total':          total,
            'page':           page,
            'page_size':      page_size,
            'total_pages':    max((total + page_size - 1) // page_size, 1),
        })


# ── KPI aggregation helpers ───────────────────────────────────────────────────

# Allowed SQL aggregation functions
_VALID_AGGS = {'sum', 'avg', 'count', 'min', 'max'}

# Allowed filter operators per field-type family
_NUMERIC_TYPES  = {'integer', 'decimal', 'latitude', 'longitude'}
_DATE_TYPES     = {'date', 'datetime'}
_STRING_TYPES   = {'string'}
_BOOLEAN_TYPES  = {'boolean'}
_TIME_TYPES     = {'time'}

_TYPE_OPS = {
    'string':    {'exact', 'contains', 'startswith', 'endswith'},
    'integer':   {'exact', 'gt', 'gte', 'lt', 'lte', 'between'},
    'decimal':   {'exact', 'gt', 'gte', 'lt', 'lte', 'between'},
    'latitude':  {'exact', 'gt', 'gte', 'lt', 'lte', 'between'},
    'longitude': {'exact', 'gt', 'gte', 'lt', 'lte', 'between'},
    'date':      {'exact', 'gte', 'lte', 'between', 'relative_7d', 'relative_30d', 'relative_month'},
    'datetime':  {'exact', 'gte', 'lte', 'between', 'relative_7d', 'relative_30d', 'relative_month'},
    'boolean':   {'exact'},
    'time':      {'exact', 'gte', 'lte'},
}

# PostgreSQL DATE_TRUNC period keywords
_PERIOD_TRUNC = {'day': 'day', 'week': 'week', 'month': 'month'}


def _resolve_relative_date(op):
    """Return (start_date, end_date) for relative date operators."""
    today = date.today()
    if op == 'relative_7d':
        return today - timedelta(days=7), today
    if op == 'relative_30d':
        return today - timedelta(days=30), today
    if op == 'relative_month':
        return today.replace(day=1), today
    return None, None


def _build_where(filters, field_type_map):
    """
    Build a parameterised SQL WHERE clause from a list of filter dicts.

    Each filter: {"field": str, "op": str, "value": any}

    Returns (where_sql: str, params: list).
    where_sql is empty string if no filters provided.
    Raises ValueError for unknown fields or operators.
    """
    clauses = []
    params  = []

    for f in filters:
        field = f.get('field')
        op    = f.get('op')
        value = f.get('value')

        if field not in field_type_map:
            raise ValueError(f"Campo desconocido: '{field}'")

        ftype   = field_type_map[field]
        allowed = _TYPE_OPS.get(ftype, set())

        if op not in allowed:
            raise ValueError(
                f"Operador '{op}' no válido para campo '{field}' (tipo {ftype}). "
                f"Permitidos: {', '.join(sorted(allowed))}"
            )

        col = f'"{field}"'

        if op == 'exact':
            clauses.append(f'{col} = %s')
            params.append(value)
        elif op == 'contains':
            clauses.append(f'{col} ILIKE %s')
            params.append(f'%{value}%')
        elif op == 'startswith':
            clauses.append(f'{col} ILIKE %s')
            params.append(f'{value}%')
        elif op == 'endswith':
            clauses.append(f'{col} ILIKE %s')
            params.append(f'%{value}')
        elif op == 'gt':
            clauses.append(f'{col} > %s')
            params.append(value)
        elif op == 'gte':
            clauses.append(f'{col} >= %s')
            params.append(value)
        elif op == 'lt':
            clauses.append(f'{col} < %s')
            params.append(value)
        elif op == 'lte':
            clauses.append(f'{col} <= %s')
            params.append(value)
        elif op == 'between':
            if not isinstance(value, (list, tuple)) or len(value) != 2:
                raise ValueError(f"'between' requiere una lista [desde, hasta] para '{field}'")
            clauses.append(f'{col} BETWEEN %s AND %s')
            params.extend(value)
        elif op in ('relative_7d', 'relative_30d', 'relative_month'):
            start, end = _resolve_relative_date(op)
            clauses.append(f'{col} BETWEEN %s AND %s')
            params.extend([start.isoformat(), end.isoformat()])

    where_sql = ('WHERE ' + ' AND '.join(clauses)) if clauses else ''
    return where_sql, params


class TableKpiView(APIView):
    """
    POST /api/ingestion/tables/<table_name>/kpi/

    Aggregate data from a dynamic table with optional filters and grouping.

    Request body (JSON):
    {
        "metric_field": "monto",          # column to aggregate (required unless agg=count)
        "metric_agg":   "sum",            # sum | avg | count | min | max  (required)
        "group_field":  "fecha",          # optional: column to group results by
        "group_period": "month",          # optional: day | week | month (only for date/datetime group_field)
        "filters": [                      # optional list of filter conditions
            {"field": "estado", "op": "exact",   "value": "activo"},
            {"field": "monto",  "op": "gte",     "value": 1000},
            {"field": "fecha",  "op": "between", "value": ["2024-01-01", "2024-12-31"]}
        ],
        "limit": 20                       # max number of groups returned (default 20, max 200)
    }

    Response:
    {
        "results": [{"group": "2024-01", "value": 45230.50}, ...],
        "metric_field": "monto",
        "metric_agg":   "sum",
        "total_groups": 2
    }
    """
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request, table_name):
        # 1. Validate table belongs to a known schema
        known = _get_known_table_names()
        if table_name not in known:
            return Response(
                {'error': f"No se encontró el esquema '{table_name}'."},
                status=status.HTTP_404_NOT_FOUND,
            )

        # 2. Load field metadata for this table (name → type map)
        try:
            schema = DatasetTemplate.objects.get(table_name=table_name)
        except DatasetTemplate.DoesNotExist:
            return Response({'error': 'Esquema no encontrado.'}, status=404)

        field_type_map = {
            f.destination_field: f.field_type
            for f in schema.fields.all()
        }

        # 3. Parse request body
        body         = request.data
        metric_field = body.get('metric_field', '')
        metric_agg   = body.get('metric_agg', 'count').lower()
        group_field  = body.get('group_field', '')
        group_period = body.get('group_period', 'month').lower()
        filters      = body.get('filters', [])
        try:
            limit = min(int(body.get('limit', 20)), 200)
        except (ValueError, TypeError):
            limit = 20

        # 4. Validate aggregation
        if metric_agg not in _VALID_AGGS:
            return Response(
                {'error': f"'metric_agg' debe ser uno de: {', '.join(sorted(_VALID_AGGS))}."},
                status=400,
            )

        # 5. Validate metric_field (required for all aggs except count)
        if metric_agg != 'count':
            if not metric_field:
                return Response({'error': "'metric_field' es obligatorio para la agregación seleccionada."}, status=400)
            if metric_field not in field_type_map:
                return Response({'error': f"Campo métrica desconocido: '{metric_field}'."}, status=400)

        # 6. Validate group_field if provided
        if group_field and group_field not in field_type_map:
            return Response({'error': f"Campo de agrupación desconocido: '{group_field}'."}, status=400)

        # 7. Build WHERE clause
        try:
            where_sql, where_params = _build_where(filters, field_type_map)
        except ValueError as exc:
            return Response({'error': str(exc)}, status=400)

        # 8. Build SELECT and GROUP BY
        if metric_agg == 'count':
            metric_expr = 'COUNT(*)'
        else:
            metric_expr = f'{metric_agg.upper()}("{metric_field}")'

        if group_field:
            gtype = field_type_map.get(group_field, 'string')
            if gtype in _DATE_TYPES and group_period in _PERIOD_TRUNC:
                trunc = _PERIOD_TRUNC[group_period]
                group_expr   = f"DATE_TRUNC('{trunc}', \"{group_field}\")"
                group_select = f"TO_CHAR(DATE_TRUNC('{trunc}', \"{group_field}\"), 'YYYY-MM-DD') AS grp"
            else:
                group_expr   = f'"{group_field}"'
                group_select = f'"{group_field}"::text AS grp'

            sql = (
                f'SELECT {group_select}, {metric_expr} AS val '
                f'FROM "{table_name}" '
                f'{where_sql} '
                f'GROUP BY {group_expr} '
                f'ORDER BY {group_expr} '
                f'LIMIT %s'
            )
            params = where_params + [limit]
        else:
            # Scalar result — no grouping
            sql    = f'SELECT {metric_expr} AS val FROM "{table_name}" {where_sql}'
            params = where_params

        # 9. Execute
        try:
            with connection.cursor() as cur:
                cur.execute(sql, params)
                rows = cur.fetchall()
        except (OperationalError, ProgrammingError) as exc:
            return Response(
                {'error': f"Error al ejecutar la consulta: {str(exc)}"},
                status=500,
            )

        # 10. Format response
        if group_field:
            results = [
                {'group': str(row[0]) if row[0] is not None else None,
                 'value': float(row[1]) if row[1] is not None else None}
                for row in rows
            ]
        else:
            scalar = rows[0][0] if rows else None
            results = [{'group': None, 'value': float(scalar) if scalar is not None else None}]

        return Response({
            'results':      results,
            'metric_field': metric_field,
            'metric_agg':   metric_agg,
            'group_field':  group_field or None,
            'group_period': group_period if group_field else None,
            'total_groups': len(results),
        })

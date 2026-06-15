"""
CRUD API for SavedAnalyticsChart — user-saved Analytics chart configs.
"""
from django.shortcuts import get_object_or_404
from rest_framework import permissions, status
from rest_framework.response import Response
from rest_framework.views import APIView

from ...models.saved_analytics_chart import SavedAnalyticsChart


def _serialize(chart: SavedAnalyticsChart) -> dict:
    return {
        'id':         chart.id,
        'name':       chart.name,
        'table_name': chart.table_name,
        'schema_id':  chart.schema_id,
        'config':     chart.config or {},
        'filters':    chart.filters or [],
        'created_at': chart.created_at.isoformat(),
        'updated_at': chart.updated_at.isoformat(),
    }


class SavedAnalyticsChartListView(APIView):
    """
    GET  /api/ingestion/analytics-charts/         → list current user's saved charts
    POST /api/ingestion/analytics-charts/         → create/upsert by (owner, name)
    """
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        qs = SavedAnalyticsChart.objects.filter(owner=request.user)
        return Response({'results': [_serialize(c) for c in qs]})

    def post(self, request):
        name = (request.data.get('name') or '').strip()
        if not name:
            return Response({'error': 'El nombre es obligatorio.'}, status=status.HTTP_400_BAD_REQUEST)
        if len(name) > 120:
            return Response({'error': 'El nombre no puede superar los 120 caracteres.'}, status=status.HTTP_400_BAD_REQUEST)

        table_name = (request.data.get('table_name') or '').strip()
        if not table_name:
            return Response({'error': 'Debe haber una tabla seleccionada.'}, status=status.HTTP_400_BAD_REQUEST)

        chart, created = SavedAnalyticsChart.objects.update_or_create(
            owner=request.user,
            name=name,
            defaults={
                'table_name': table_name,
                'schema_id':  request.data.get('schema_id'),
                'config':     request.data.get('config') or {},
                'filters':    request.data.get('filters') or [],
            },
        )
        return Response(
            {**_serialize(chart), 'created': created},
            status=status.HTTP_201_CREATED if created else status.HTTP_200_OK,
        )


class SavedAnalyticsChartDetailView(APIView):
    """
    DELETE /api/ingestion/analytics-charts/<int:pk>/  → remove a saved chart owned by the requester
    """
    permission_classes = [permissions.IsAuthenticated]

    def delete(self, request, pk):
        chart = get_object_or_404(SavedAnalyticsChart, pk=pk, owner=request.user)
        chart.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)

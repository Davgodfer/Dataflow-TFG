from rest_framework import generics, permissions
from ...models.dataset_template import DatasetTemplate
from ..serializers import DatasetTemplateListSerializer, DatasetTemplateCreateSerializer


class TemplateListCreateView(generics.ListCreateAPIView):
    """
    GET  /api/ingestion/templates/  - list all active templates
    POST /api/ingestion/templates/  - create a new template (with optional inline fields)
    """
    permission_classes = [permissions.IsAuthenticated]
    queryset = DatasetTemplate.objects.filter(is_active=True)

    def get_serializer_class(self):
        if self.request.method == 'POST':
            return DatasetTemplateCreateSerializer
        return DatasetTemplateListSerializer

    def perform_create(self, serializer):
        serializer.save(created_by=self.request.user)

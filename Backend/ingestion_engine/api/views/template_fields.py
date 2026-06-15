from rest_framework import generics, permissions
from ...models.template_field import TemplateField
from ..serializers import TemplateFieldSerializer


class TemplateFieldListView(generics.ListAPIView):
    """
    GET /api/ingestion/templates/<id>/fields/

    Returns all field definitions for a given template.
    Used by the frontend to populate the column mapper dropdowns.
    """
    permission_classes = [permissions.IsAuthenticated]
    serializer_class = TemplateFieldSerializer

    def get_queryset(self):
        return (
            TemplateField.objects
            .filter(template_id=self.kwargs['pk'])
            .prefetch_related('validation_rules')
            .order_by('order')
        )

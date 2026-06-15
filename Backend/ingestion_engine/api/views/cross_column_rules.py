"""
GET    /api/ingestion/schemas/{id}/cross-rules/    → list rules of the template
POST   /api/ingestion/schemas/{id}/cross-rules/    → create
PUT    /api/ingestion/cross-rules/{pk}/            → full update
PATCH  /api/ingestion/cross-rules/{pk}/            → partial update
DELETE /api/ingestion/cross-rules/{pk}/            → delete

Mirrors the structure of validation_rules.py: same auth, same response shape,
same template-ownership enforcement.
"""
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status, permissions

from ...models import DatasetTemplate, CrossColumnRule
from ...api.serializers import CrossColumnRuleSerializer

class TemplateCrossColumnRulesView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request, pk):
        try:
            template = DatasetTemplate.objects.get(pk=pk)
        except DatasetTemplate.DoesNotExist:
            return Response({'error': 'Esquema no encontrado.'}, status=status.HTTP_404_NOT_FOUND)

        rules = (
            CrossColumnRule.objects
            .filter(template=template)
            .select_related('field_a', 'field_b')
            .order_by('order', 'id')
        )
        return Response(CrossColumnRuleSerializer(rules, many=True).data)

    def post(self, request, pk):
        try:
            template = DatasetTemplate.objects.get(pk=pk)
        except DatasetTemplate.DoesNotExist:
            return Response({'error': 'Esquema no encontrado.'}, status=status.HTTP_404_NOT_FOUND)

        serializer = CrossColumnRuleSerializer(data=request.data)
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

        # Enforce that referenced fields belong to this template (defence in depth;
        # the serializer already checks both fields share the same template).
        field_a = serializer.validated_data['field_a']
        field_b = serializer.validated_data['field_b']
        if field_a.template_id != template.pk or field_b.template_id != template.pk:
            return Response(
                {'error': 'Los campos referenciados deben pertenecer a este esquema.'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        rule = serializer.save(template=template)
        return Response(CrossColumnRuleSerializer(rule).data, status=status.HTTP_201_CREATED)

class CrossColumnRuleDetailView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def _get_rule(self, pk):
        try:
            return (
                CrossColumnRule.objects
                .select_related('template', 'field_a', 'field_b')
                .get(pk=pk)
            )
        except CrossColumnRule.DoesNotExist:
            return None

    def put(self, request, pk):
        rule = self._get_rule(pk)
        if rule is None:
            return Response({'error': 'Regla no encontrada.'}, status=status.HTTP_404_NOT_FOUND)
        serializer = CrossColumnRuleSerializer(rule, data=request.data)
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
        serializer.save()
        return Response(serializer.data)

    def patch(self, request, pk):
        rule = self._get_rule(pk)
        if rule is None:
            return Response({'error': 'Regla no encontrada.'}, status=status.HTTP_404_NOT_FOUND)
        serializer = CrossColumnRuleSerializer(rule, data=request.data, partial=True)
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
        serializer.save()
        return Response(serializer.data)

    def delete(self, request, pk):
        rule = self._get_rule(pk)
        if rule is None:
            return Response({'error': 'Regla no encontrada.'}, status=status.HTTP_404_NOT_FOUND)
        rule.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)

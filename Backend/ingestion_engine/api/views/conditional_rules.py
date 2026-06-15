"""
GET    /api/ingestion/schemas/{id}/conditional-rules/    → list
POST   /api/ingestion/schemas/{id}/conditional-rules/    → create
PUT    /api/ingestion/conditional-rules/{pk}/            → full update
PATCH  /api/ingestion/conditional-rules/{pk}/            → partial update
DELETE /api/ingestion/conditional-rules/{pk}/            → delete

Mirrors cross_column_rules.py: same auth, same response shape, same
template-ownership enforcement. The serializer enforces:
  - condition_field and target_field share the same template
  - condition_value required unless operator is is_empty / is_not_empty
  - target_params required for min_value / max_value / allowed_values
"""
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status, permissions

from ...models import DatasetTemplate, ConditionalRule
from ...api.serializers import ConditionalRuleSerializer

class TemplateConditionalRulesView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request, pk):
        try:
            template = DatasetTemplate.objects.get(pk=pk)
        except DatasetTemplate.DoesNotExist:
            return Response({'error': 'Esquema no encontrado.'}, status=status.HTTP_404_NOT_FOUND)
        rules = (
            ConditionalRule.objects
            .filter(template=template)
            .select_related('condition_field', 'target_field')
            .order_by('order', 'id')
        )
        return Response(ConditionalRuleSerializer(rules, many=True).data)

    def post(self, request, pk):
        try:
            template = DatasetTemplate.objects.get(pk=pk)
        except DatasetTemplate.DoesNotExist:
            return Response({'error': 'Esquema no encontrado.'}, status=status.HTTP_404_NOT_FOUND)
        serializer = ConditionalRuleSerializer(data=request.data)
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
        cf = serializer.validated_data['condition_field']
        tf = serializer.validated_data['target_field']
        if cf.template_id != template.pk or tf.template_id != template.pk:
            return Response(
                {'error': 'Los campos referenciados deben pertenecer a este esquema.'},
                status=status.HTTP_400_BAD_REQUEST,
            )
        rule = serializer.save(template=template)
        return Response(ConditionalRuleSerializer(rule).data, status=status.HTTP_201_CREATED)

class ConditionalRuleDetailView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def _get(self, pk):
        try:
            return (
                ConditionalRule.objects
                .select_related('template', 'condition_field', 'target_field')
                .get(pk=pk)
            )
        except ConditionalRule.DoesNotExist:
            return None

    def put(self, request, pk):
        rule = self._get(pk)
        if rule is None:
            return Response({'error': 'Regla no encontrada.'}, status=status.HTTP_404_NOT_FOUND)
        serializer = ConditionalRuleSerializer(rule, data=request.data)
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
        serializer.save()
        return Response(serializer.data)

    def patch(self, request, pk):
        rule = self._get(pk)
        if rule is None:
            return Response({'error': 'Regla no encontrada.'}, status=status.HTTP_404_NOT_FOUND)
        serializer = ConditionalRuleSerializer(rule, data=request.data, partial=True)
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
        serializer.save()
        return Response(serializer.data)

    def delete(self, request, pk):
        rule = self._get(pk)
        if rule is None:
            return Response({'error': 'Regla no encontrada.'}, status=status.HTTP_404_NOT_FOUND)
        rule.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)

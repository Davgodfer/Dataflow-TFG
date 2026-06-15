"""
Validation rule CRUD endpoints.

GET    /api/ingestion/schemas/{id}/rules/    → all rules for every field of the template
POST   /api/ingestion/schemas/{id}/rules/    → create a new rule for a field
PUT    /api/ingestion/validation-rules/{pk}/ → full update
PATCH  /api/ingestion/validation-rules/{pk}/ → partial update
DELETE /api/ingestion/validation-rules/{pk}/ → delete
"""
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status, permissions

from ...models import DatasetTemplate, FieldValidationRule
from ...api.serializers import FieldValidationRuleSerializer


class TemplateValidationRulesView(APIView):
    """
    GET  /api/ingestion/schemas/{id}/rules/  — list all rules for the template's fields.
    POST /api/ingestion/schemas/{id}/rules/  — create a rule for one of the template's fields.

    POST body:
        {
          "template_field": <field_id>,
          "rule_type": "min_value",
          "params": {"min": 0},
          "severity": "error",
          "custom_message": "",
          "order": 0
        }
    """
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request, pk):
        try:
            template = DatasetTemplate.objects.get(pk=pk)
        except DatasetTemplate.DoesNotExist:
            return Response({'error': 'Esquema no encontrado.'}, status=status.HTTP_404_NOT_FOUND)

        rules = FieldValidationRule.objects.filter(
            template_field__template=template
        ).select_related('template_field').order_by('template_field__order', 'order')

        serializer = FieldValidationRuleSerializer(rules, many=True)
        return Response(serializer.data)

    def post(self, request, pk):
        try:
            template = DatasetTemplate.objects.get(pk=pk)
        except DatasetTemplate.DoesNotExist:
            return Response({'error': 'Esquema no encontrado.'}, status=status.HTTP_404_NOT_FOUND)

        serializer = FieldValidationRuleSerializer(data=request.data)
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

        # Ensure the referenced field belongs to this template
        field = serializer.validated_data['template_field']
        if field.template_id != template.pk:
            return Response(
                {'error': 'El campo no pertenece a este esquema.'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        rule = serializer.save()
        return Response(FieldValidationRuleSerializer(rule).data, status=status.HTTP_201_CREATED)


class ValidationRuleDetailView(APIView):
    """
    PUT   /api/ingestion/validation-rules/{pk}/ — full update
    PATCH /api/ingestion/validation-rules/{pk}/ — partial update
    DELETE /api/ingestion/validation-rules/{pk}/ — delete
    """
    permission_classes = [permissions.IsAuthenticated]

    def _get_rule(self, pk):
        try:
            return FieldValidationRule.objects.select_related('template_field__template').get(pk=pk)
        except FieldValidationRule.DoesNotExist:
            return None

    def put(self, request, pk):
        rule = self._get_rule(pk)
        if rule is None:
            return Response({'error': 'Regla no encontrada.'}, status=status.HTTP_404_NOT_FOUND)
        serializer = FieldValidationRuleSerializer(rule, data=request.data)
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
        serializer.save()
        return Response(serializer.data)

    def patch(self, request, pk):
        rule = self._get_rule(pk)
        if rule is None:
            return Response({'error': 'Regla no encontrada.'}, status=status.HTTP_404_NOT_FOUND)
        serializer = FieldValidationRuleSerializer(rule, data=request.data, partial=True)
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

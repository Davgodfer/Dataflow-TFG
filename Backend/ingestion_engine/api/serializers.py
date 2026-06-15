from rest_framework import serializers
from ..models import DatasetTemplate, TemplateField, FieldValidationRule, CrossColumnRule, ConditionalRule, ImportJob, ImportError, SavedColumnMapping


class FieldValidationRuleSerializer(serializers.ModelSerializer):
    class Meta:
        model = FieldValidationRule
        fields = [
            'id', 'template_field', 'rule_type', 'phase',
            'params', 'severity', 'custom_message', 'is_active', 'order',
        ]

    def validate(self, data):
        rule_type = data.get('rule_type', getattr(self.instance, 'rule_type', None))
        phase = data.get('phase', getattr(self.instance, 'phase', 'pre'))
        # Enforce phase consistency with rule_type
        if rule_type in FieldValidationRule.POST_RULE_TYPES:
            data['phase'] = 'post'
        elif rule_type in FieldValidationRule.PRE_RULE_TYPES:
            data['phase'] = 'pre'
        # Validate required params per rule_type
        params = data.get('params', getattr(self.instance, 'params', {}))
        _validate_rule_params(rule_type, params)
        return data


def _validate_rule_params(rule_type, params):
    """Check that params contain the required keys for each rule type."""
    requirements = {
        'min_length':     ['min'],
        'max_length':     ['max'],
        'min_value':      ['min'],
        'max_value':      ['max'],
        'regex':          ['pattern'],
        'allowed_values': ['values'],
        'ref_integrity':  ['ref_table', 'ref_column'],
    }
    required_keys = requirements.get(rule_type, [])
    missing = [k for k in required_keys if k not in params]
    if missing:
        raise serializers.ValidationError(
            {
                'params': (
                    f"La regla '{rule_type}' requiere los parámetros: "
                    f"{', '.join(missing)}."
                )
            }
        )


class CrossColumnRuleSerializer(serializers.ModelSerializer):
    field_a_name = serializers.CharField(source='field_a.destination_field', read_only=True)
    field_b_name = serializers.CharField(source='field_b.destination_field', read_only=True)
    operator_symbol = serializers.SerializerMethodField()

    class Meta:
        model = CrossColumnRule
        fields = [
            'id', 'template',
            'field_a', 'field_a_name',
            'operator', 'operator_symbol',
            'field_b', 'field_b_name',
            'severity', 'custom_message', 'is_active', 'order',
        ]
        read_only_fields = ['template']

    def get_operator_symbol(self, obj):
        return dict(CrossColumnRule.OPERATOR_CHOICES).get(obj.operator, obj.operator)

    def validate(self, data):
        field_a = data.get('field_a', getattr(self.instance, 'field_a', None))
        field_b = data.get('field_b', getattr(self.instance, 'field_b', None))
        if field_a and field_b:
            if field_a.pk == field_b.pk:
                raise serializers.ValidationError(
                    {'field_b': "field_a y field_b deben ser distintos."}
                )
            if field_a.template_id != field_b.template_id:
                raise serializers.ValidationError(
                    {'field_b': "field_a y field_b deben pertenecer al mismo esquema."}
                )
        return data


class ConditionalRuleSerializer(serializers.ModelSerializer):
    condition_field_name = serializers.CharField(source='condition_field.destination_field', read_only=True)
    target_field_name    = serializers.CharField(source='target_field.destination_field',    read_only=True)
    operator_symbol      = serializers.SerializerMethodField()
    assertion_label      = serializers.SerializerMethodField()

    class Meta:
        model = ConditionalRule
        fields = [
            'id', 'template',
            'condition_field', 'condition_field_name',
            'condition_operator', 'operator_symbol', 'condition_value',
            'target_field', 'target_field_name',
            'target_assertion', 'assertion_label', 'target_params',
            'severity', 'custom_message', 'is_active', 'order',
        ]
        read_only_fields = ['template']

    def get_operator_symbol(self, obj):
        return dict(ConditionalRule.CONDITION_OPERATOR_CHOICES).get(obj.condition_operator, obj.condition_operator)

    def get_assertion_label(self, obj):
        return dict(ConditionalRule.ASSERTION_CHOICES).get(obj.target_assertion, obj.target_assertion)

    def validate(self, data):
        cond_field   = data.get('condition_field') or getattr(self.instance, 'condition_field', None)
        target_field = data.get('target_field')    or getattr(self.instance, 'target_field',    None)
        if cond_field and target_field and cond_field.template_id != target_field.template_id:
            raise serializers.ValidationError(
                {'target_field': "condition_field y target_field deben pertenecer al mismo esquema."}
            )

        op = data.get('condition_operator', getattr(self.instance, 'condition_operator', None))
        cond_value = data.get('condition_value', getattr(self.instance, 'condition_value', ''))
        if op not in ('is_empty', 'is_not_empty') and (cond_value is None or cond_value == ''):
            raise serializers.ValidationError(
                {'condition_value': "El valor es obligatorio salvo para operadores is_empty / is_not_empty."}
            )

        assertion = data.get('target_assertion', getattr(self.instance, 'target_assertion', None))
        params    = data.get('target_params',    getattr(self.instance, 'target_params',    {})) or {}
        if assertion == 'min_value' and 'min' not in params:
            raise serializers.ValidationError({'target_params': "Falta el parámetro 'min'."})
        if assertion == 'max_value' and 'max' not in params:
            raise serializers.ValidationError({'target_params': "Falta el parámetro 'max'."})
        if assertion == 'allowed_values' and not params.get('values'):
            raise serializers.ValidationError({'target_params': "Falta el parámetro 'values' (lista no vacía)."})
        return data


class TemplateFieldSerializer(serializers.ModelSerializer):
    validation_rules = FieldValidationRuleSerializer(many=True, read_only=True)

    class Meta:
        model = TemplateField
        fields = [
            'id', 'source_header', 'destination_field',
            'field_type', 'is_required', 'is_key', 'order', 'validation_rule',
            'validation_rules',
        ]


class DatasetTemplateListSerializer(serializers.ModelSerializer):
    field_count = serializers.SerializerMethodField()

    class Meta:
        model = DatasetTemplate
        fields = [
            'id', 'name', 'description', 'target_table', 'table_name',
            'import_strategy',
            'key_columns', 'is_active', 'field_count', 'created_at',
        ]

    def get_field_count(self, obj):
        return obj.fields.count()


class DatasetTemplateCreateSerializer(serializers.ModelSerializer):
    fields_data = TemplateFieldSerializer(many=True, required=False, write_only=True)

    class Meta:
        model = DatasetTemplate
        fields = [
            'id', 'name', 'description', 'target_table',
            'import_strategy',
            'fields_data',
        ]

    def create(self, validated_data):
        fields_data = validated_data.pop('fields_data', [])
        template = DatasetTemplate.objects.create(**validated_data)
        for field_data in fields_data:
            TemplateField.objects.create(template=template, **field_data)
        return template


class ImportErrorSerializer(serializers.ModelSerializer):
    class Meta:
        model = ImportError
        fields = [
            'row_number', 'column_name', 'raw_value',
            'error_code', 'message', 'severity',
        ]


class ImportJobSerializer(serializers.ModelSerializer):
    template_name = serializers.CharField(source='template.name', read_only=True, default=None)

    class Meta:
        model = ImportJob
        fields = [
            'id', 'template', 'template_name', 'original_filename',
            'file_size_kb', 'file_extension', 'status', 'status_message',
            'total_rows', 'imported_rows', 'error_rows', 'skipped_rows',
            'duration_seconds', 'created_at', 'completed_at',
        ]
        read_only_fields = fields


class SavedColumnMappingSerializer(serializers.ModelSerializer):
    class Meta:
        model = SavedColumnMapping
        fields = ['id', 'template', 'name', 'mapping', 'is_default', 'created_at']
        read_only_fields = ['created_at']

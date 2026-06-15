from django.db import models

from .dataset_template import DatasetTemplate
from .template_field import TemplateField


class ConditionalRule(models.Model):
    """
    A conditional ("if-then") validation rule attached to a DatasetTemplate.

    Evaluates `target_assertion` on `target_field` *only when* the antecedent
    `(condition_field, condition_operator, condition_value)` holds for the
    current row.

    Examples:
      SI tipo_contrato = "externo"  ENTONCES  empresa_proveedora  is required
      SI tiene_descuento = true     ENTONCES  porcentaje_descuento  min_value 0.01
      SI estado = "ACTIVO"          ENTONCES  fecha_baja            must_be_empty

    Distinct from CrossColumnRule (which compares two columns directly):
    here the relationship between the two columns is *implication*, not
    direct comparison.
    """

    # Operadores compartidos con CrossColumnRule + dos específicos para
    # condiciones sobre presencia de valor.
    CONDITION_OPERATOR_CHOICES = [
        ('eq',           '='),
        ('neq',          '≠'),
        ('lt',           '<'),
        ('lte',          '≤'),
        ('gt',           '>'),
        ('gte',          '≥'),
        ('is_empty',     'está vacío'),
        ('is_not_empty', 'tiene valor'),
    ]

    ASSERTION_CHOICES = [
        ('required',       'es obligatorio'),
        ('must_be_empty',  'debe estar vacío'),
        ('min_value',      'valor mínimo'),
        ('max_value',      'valor máximo'),
        ('allowed_values', 'valores permitidos'),
    ]

    SEVERITY_CHOICES = [
        ('error',   'Error (bloquea fila)'),
        ('warning', 'Aviso'),
    ]

    template = models.ForeignKey(
        DatasetTemplate,
        on_delete=models.CASCADE,
        related_name='conditional_rules',
    )
    condition_field = models.ForeignKey(
        TemplateField,
        on_delete=models.CASCADE,
        related_name='cond_rules_as_trigger',
    )
    condition_operator = models.CharField(max_length=15, choices=CONDITION_OPERATOR_CHOICES)
    condition_value = models.CharField(
        max_length=500, blank=True,
        help_text="Vacío si el operador es is_empty/is_not_empty.",
    )
    target_field = models.ForeignKey(
        TemplateField,
        on_delete=models.CASCADE,
        related_name='cond_rules_as_target',
    )
    target_assertion = models.CharField(max_length=20, choices=ASSERTION_CHOICES)
    target_params = models.JSONField(
        default=dict, blank=True,
        help_text=(
            "Parámetros de la asserción. "
            "min_value: {\"min\": ...}, max_value: {\"max\": ...}, "
            "allowed_values: {\"values\": [...]}."
        ),
    )
    severity = models.CharField(
        max_length=10, choices=SEVERITY_CHOICES, default='error',
    )
    custom_message = models.CharField(
        max_length=500, blank=True,
        help_text="Si está vacío se genera un mensaje automático en español.",
    )
    is_active = models.BooleanField(default=True)
    order = models.PositiveSmallIntegerField(
        default=0,
        help_text="Orden de evaluación dentro de las reglas condicionales del template.",
    )

    class Meta:
        db_table = 'ingestion_conditional_rule'
        ordering = ['template', 'order']
        verbose_name = 'Conditional Rule'
        verbose_name_plural = 'Conditional Rules'

    def __str__(self):
        op = dict(self.CONDITION_OPERATOR_CHOICES).get(self.condition_operator, self.condition_operator)
        ass = dict(self.ASSERTION_CHOICES).get(self.target_assertion, self.target_assertion)
        if self.condition_operator in ('is_empty', 'is_not_empty'):
            cond = f"{self.condition_field.destination_field} {op}"
        else:
            cond = f"{self.condition_field.destination_field} {op} {self.condition_value!r}"
        return f"SI {cond} ENTONCES {self.target_field.destination_field} {ass} [{self.severity}]"

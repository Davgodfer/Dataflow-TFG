from django.db import models

from .dataset_template import DatasetTemplate
from .template_field import TemplateField


class CrossColumnRule(models.Model):
    """
    A relational constraint between two TemplateField columns of the same
    DatasetTemplate, evaluated row-by-row during pre-import validation.

    Examples:
      fecha_inicio  ≤  fecha_fin
      salario_min   <  salario_max
      nivel_padre   <  nivel_hijo

    Distinct from FieldValidationRule (which is field-scoped, 1:1 with one
    TemplateField). A CrossColumnRule lives at the template level and refers
    to two of the template's fields by FK.
    """

    OPERATOR_CHOICES = [
        ('lt',  '<'),
        ('lte', '≤'),
        ('gt',  '>'),
        ('gte', '≥'),
        ('eq',  '='),
        ('neq', '≠'),
    ]
    OPERATOR_KEYS = {k for k, _ in OPERATOR_CHOICES}

    SEVERITY_CHOICES = [
        ('error',   'Error (bloquea fila)'),
        ('warning', 'Aviso'),
    ]

    template = models.ForeignKey(
        DatasetTemplate,
        on_delete=models.CASCADE,
        related_name='cross_column_rules',
    )
    field_a = models.ForeignKey(
        TemplateField,
        on_delete=models.CASCADE,
        related_name='cross_rules_as_a',
    )
    operator = models.CharField(max_length=4, choices=OPERATOR_CHOICES)
    field_b = models.ForeignKey(
        TemplateField,
        on_delete=models.CASCADE,
        related_name='cross_rules_as_b',
    )
    severity = models.CharField(
        max_length=10, choices=SEVERITY_CHOICES, default='error',
    )
    custom_message = models.CharField(
        max_length=500, blank=True,
        help_text="Mensaje de error personalizado (opcional). Si está vacío se genera automáticamente.",
    )
    is_active = models.BooleanField(default=True)
    order = models.PositiveSmallIntegerField(
        default=0,
        help_text="Orden de evaluación dentro de las cross-rules del template.",
    )

    class Meta:
        db_table = 'ingestion_cross_column_rule'
        ordering = ['template', 'order']
        verbose_name = 'Cross-column Rule'
        verbose_name_plural = 'Cross-column Rules'

    def __str__(self):
        op_symbol = dict(self.OPERATOR_CHOICES).get(self.operator, self.operator)
        return (
            f"{self.field_a.destination_field} {op_symbol} "
            f"{self.field_b.destination_field} [{self.severity}]"
        )

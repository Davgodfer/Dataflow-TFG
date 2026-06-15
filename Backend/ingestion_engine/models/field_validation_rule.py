from django.db import models
from .template_field import TemplateField


class FieldValidationRule(models.Model):
    """
    A typed, parameterized validation rule attached to a TemplateField.

    Replaces the single validation_rule (regex string) in TemplateField
    with a rich N:1 relationship that supports multiple rules per field
    and two execution phases (pre-import and post-import).

    Pre-import rules  are row-level and execute inside ValidationService.validate()
                      before any data is written to the database.
    Post-import rules execute after the staging→active merge via PostImportValidator,
                      querying the live table to detect constraint violations.
    """

    RULE_TYPES = [
        # ── Pre-importación ────────────────────────────────────────────────
        ('required',           'Campo obligatorio'),
        ('min_length',         'Longitud mínima (texto)'),
        ('max_length',         'Longitud máxima (texto)'),
        ('min_value',          'Valor mínimo (número/fecha/hora)'),
        ('max_value',          'Valor máximo (número/fecha/hora)'),
        ('regex',              'Expresión regular'),
        ('allowed_values',     'Lista de valores permitidos'),
        ('unique_batch',       'Único en el lote importado'),
        ('email_format',       'Formato de email'),
        ('url_format',         'Formato de URL'),
        ('dni_format',         'Formato DNI (España)'),
        ('nie_format',         'Formato NIE (España)'),
        ('cif_format',         'Formato CIF (empresas, España)'),
        ('iban_format',        'Formato IBAN'),
        ('postal_code_format', 'Código Postal (España)'),
        ('plate_format',       'Matrícula (España)'),
        ('time_interval',      'Intervalo temporal (jornada laboral)'),
        ('statistical_outlier','Outlier estadístico (lote)'),
        ('url_reachable',      'URL alcanzable (comprobación HTTP)'),
        ('email_reachable',    'Email con dominio alcanzable (MX DNS)'),
        # ── Post-importación ───────────────────────────────────────────────
        ('unique_table',       'Único en la tabla activa'),
        ('ref_integrity',      'Integridad referencial'),
    ]

    PRE_RULE_TYPES = {
        'required', 'min_length', 'max_length',
        'min_value', 'max_value', 'regex',
        'allowed_values', 'unique_batch',
        'email_format', 'url_format',
        'dni_format', 'nie_format', 'cif_format',
        'iban_format', 'postal_code_format', 'plate_format',
        'time_interval', 'statistical_outlier', 'url_reachable',
        'email_reachable',
    }
    POST_RULE_TYPES = {'unique_table', 'ref_integrity'}

    PHASE_CHOICES = [
        ('pre',  'Pre-importación'),
        ('post', 'Post-importación'),
    ]

    SEVERITY_CHOICES = [
        ('error',   'Error (bloquea fila)'),
        ('warning', 'Aviso'),
    ]

    template_field = models.ForeignKey(
        TemplateField,
        on_delete=models.CASCADE,
        related_name='validation_rules',
    )
    rule_type = models.CharField(max_length=30, choices=RULE_TYPES)
    phase = models.CharField(
        max_length=10, choices=PHASE_CHOICES, default='pre',
        help_text="'pre' = ejecutar antes de importar; 'post' = ejecutar tras el merge.",
    )
    params = models.JSONField(
        default=dict, blank=True,
        help_text=(
            "Parámetros de la regla. Ejemplos: "
            "min_value: {\"min\": 0}, "
            "regex: {\"pattern\": \"^[A-Z]{2}\\\\d{4}$\"}, "
            "allowed_values: {\"values\": [\"ACTIVO\", \"INACTIVO\"]}, "
            "ref_integrity: {\"ref_table\": \"programas\", \"ref_column\": \"codigo\"}."
        ),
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
        help_text="Orden de aplicación dentro del mismo campo (menor = antes).",
    )

    class Meta:
        db_table = 'ingestion_field_validation_rule'
        ordering = ['template_field', 'order', 'rule_type']
        verbose_name = 'Field Validation Rule'
        verbose_name_plural = 'Field Validation Rules'

    def __str__(self):
        return (
            f"{self.template_field.destination_field} | "
            f"{self.get_rule_type_display()} [{self.severity}]"
        )

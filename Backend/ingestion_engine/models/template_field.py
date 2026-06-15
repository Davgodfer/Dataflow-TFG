from django.db import models
from .dataset_template import DatasetTemplate


class TemplateField(models.Model):
    """
    One field (column) expected by a DatasetTemplate.
    Replaces individual entries in the mapeo_columnas dict inside
    each hardcoded function in excel_import/importaciones.py.
    """
    FIELD_TYPES = [
        ('string',    'Text'),
        ('integer',   'Integer'),
        ('decimal',   'Decimal'),
        ('date',      'Date'),
        ('datetime',  'Datetime'),
        ('boolean',   'Boolean'),
        ('time',      'Time (HH:MM:SS)'),
        ('latitude',  'Latitude (-90 to 90)'),
        ('longitude', 'Longitude (-180 to 180)'),
    ]

    template = models.ForeignKey(
        DatasetTemplate, on_delete=models.CASCADE, related_name='fields'
    )
    # The column name as it typically appears in the source file.
    # Used as a hint for auto-mapping in the frontend wizard.
    source_header = models.CharField(
        max_length=200,
        help_text="Column name as it usually appears in the source file"
    )
    # The exact Django model field or DB column name this maps to.
    destination_field = models.CharField(
        max_length=200,
        help_text="Target field in the staging model or DB column"
    )
    field_type = models.CharField(
        max_length=20, choices=FIELD_TYPES, default='string'
    )
    is_required = models.BooleanField(default=False)
    is_key = models.BooleanField(
        default=False,
        help_text="If True, this field is part of the unique merge key for the 3-table pattern."
    )
    order = models.PositiveSmallIntegerField(default=0)
    # Optional regex or built-in validator name for additional validation.
    validation_rule = models.CharField(
        max_length=500, blank=True, null=True,
        help_text="Regex pattern applied to the coerced string value"
    )

    class Meta:
        db_table = 'ingestion_template_field'
        ordering = ['template', 'order', 'source_header']
        unique_together = [('template', 'destination_field')]
        verbose_name = 'Template Field'
        verbose_name_plural = 'Template Fields'

    def __str__(self):
        return f"{self.template.name} | {self.source_header} -> {self.destination_field}"

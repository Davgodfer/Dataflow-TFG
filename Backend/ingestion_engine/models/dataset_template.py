from django.db import models
from django.contrib.auth import get_user_model

User = get_user_model()

class DatasetTemplate(models.Model):
    """
    Defines the schema that a target table/import type expects.
    Replaces the hardcoded mapeo_columnas + columnas_requeridas dicts
    that are repeated across every function in excel_import/importaciones.py.
    """
    STRATEGY_CHOICES = [
        ('staging_copy',  'PostgreSQL COPY to staging table'),
        ('staging_merge', 'Staging COPY + SQL merge stored procedure'),
        ('orm_bulk',      'Django ORM bulk_create'),
    ]

    name = models.CharField(
        max_length=200, unique=True, verbose_name='Template Name'
    )
    description = models.TextField(blank=True)

    # Where does this data land?
    target_table = models.CharField(
        max_length=200,
        help_text="Staging table name, e.g. 'EstructuraSNT_staging'"
    )
    import_strategy = models.CharField(
        max_length=30, choices=STRATEGY_CHOICES, default='staging_copy'
    )

    # When table_name is set, the system creates <table_name>, <table_name>_staging,
    # <table_name>_historico and generates CALL merge_<table_name>() automatically.
    table_name = models.CharField(
        max_length=63, blank=True, default='',
        help_text="PostgreSQL base table name (slug). Leave blank for pre-seeded templates."
    )
    key_columns = models.JSONField(
        default=list,
        help_text="List of destination_field names that form the unique merge key."
    )

    # Metadata
    created_by = models.ForeignKey(
        User, null=True, on_delete=models.SET_NULL,
        related_name='created_templates'
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        db_table = 'ingestion_dataset_template'
        ordering = ['name']
        verbose_name = 'Dataset Template'
        verbose_name_plural = 'Dataset Templates'

    def __str__(self):
        return self.name

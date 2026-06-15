from django.db import models
from django.contrib.auth import get_user_model
from .dataset_template import DatasetTemplate

User = get_user_model()


class SavedColumnMapping(models.Model):
    """
    A user-saved header mapping for a given template.
    Lets users re-apply a known mapping when uploading the same file layout
    without having to repeat the drag-and-drop / dropdown exercise each time.
    """
    template = models.ForeignKey(
        DatasetTemplate, on_delete=models.CASCADE, related_name='saved_mappings'
    )
    name = models.CharField(
        max_length=200,
        help_text="Friendly name, e.g. 'SNT from SAP v3 export'"
    )
    # { "source_header": "destination_field" } — same shape as ImportJob.column_mapping
    mapping = models.JSONField()
    created_by = models.ForeignKey(
        User, null=True, on_delete=models.SET_NULL, related_name='saved_mappings'
    )
    created_at = models.DateTimeField(auto_now_add=True)
    is_default = models.BooleanField(
        default=False,
        help_text="Auto-apply this mapping when a file is uploaded for this template"
    )

    class Meta:
        db_table = 'ingestion_saved_column_mapping'
        ordering = ['template', 'name']
        unique_together = [('template', 'name', 'created_by')]
        verbose_name = 'Saved Column Mapping'
        verbose_name_plural = 'Saved Column Mappings'

    def __str__(self):
        return f"{self.template.name} | {self.name}"

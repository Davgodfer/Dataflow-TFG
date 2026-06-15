from django.db import models
from django.contrib.auth import get_user_model

User = get_user_model()


class SavedAnalyticsChart(models.Model):
    """
    A user-saved Analytics chart configuration.

    Persists the full state of the AnalyticsDashboard for a given table:
    selected schema, filters and chart configuration (metric, aggregation,
    grouping, chart type, limit). Allows the user to restore a chart with
    one click instead of rebuilding it each time.
    """
    name = models.CharField(
        max_length=120,
        help_text="Friendly name shown in the dropdown."
    )
    owner = models.ForeignKey(
        User, on_delete=models.CASCADE, related_name='saved_analytics_charts'
    )
    # The table_name of the schema (used to relocate the schema on load).
    table_name = models.CharField(max_length=120)
    # Optional DatasetTemplate id; kept as plain int so a deleted template
    # does not cascade-delete the saved chart (the user can still re-apply
    # the config by table_name).
    schema_id = models.IntegerField(null=True, blank=True)
    # Chart configuration: { metric_field, metric_agg, group_field, group_period, chart_type, limit }
    config = models.JSONField(default=dict)
    # Filter list: [{ field, op, value }, ...]
    filters = models.JSONField(default=list)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'ingestion_saved_analytics_chart'
        ordering = ['-updated_at']
        unique_together = [('owner', 'name')]
        verbose_name = 'Saved Analytics Chart'
        verbose_name_plural = 'Saved Analytics Charts'

    def __str__(self):
        return f"{self.name} ({self.owner_id})"

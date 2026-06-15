import uuid
from django.db import models
from django.contrib.auth import get_user_model
from .dataset_template import DatasetTemplate

User = get_user_model()


class ImportJob(models.Model):
    """
    Tracks one complete upload session: from header detection (previewing)
    through mapping confirmation to the final import (completed/failed).

    The UUID primary key is exposed to the frontend so a job can be
    referenced across multiple API calls without sequential ID enumeration.
    """
    STATUS_CHOICES = [
        ('pending',    'Pending'),
        ('previewing', 'Preview generated'),
        ('importing',  'Import in progress'),
        ('completed',  'Completed'),
        ('failed',     'Failed'),
        ('cancelled',  'Cancelled'),
    ]

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    template = models.ForeignKey(
        DatasetTemplate, null=True, blank=True,
        on_delete=models.SET_NULL, related_name='jobs'
    )

    # File metadata
    original_filename = models.CharField(max_length=500)
    file_size_kb = models.FloatField(null=True, blank=True)
    file_extension = models.CharField(max_length=10)
    # Path relative to MEDIA_ROOT (e.g. ingestion_uploads/<uuid>/<name>)
    stored_file_path = models.CharField(max_length=1000)

    # The mapping the user confirmed: { "source_header": "destination_field" }
    column_mapping = models.JSONField(default=dict)
    # Detection metadata + extra import parameters (programa, version, dry_run, etc.)
    extra_params = models.JSONField(default=dict, blank=True)

    # Status
    status = models.CharField(
        max_length=20, choices=STATUS_CHOICES, default='pending', db_index=True
    )
    status_message = models.TextField(blank=True)

    # Results
    total_rows = models.IntegerField(null=True, blank=True)
    imported_rows = models.IntegerField(null=True, blank=True)
    error_rows = models.IntegerField(null=True, blank=True)
    skipped_rows = models.IntegerField(null=True, blank=True)
    duration_seconds = models.FloatField(null=True, blank=True)

    # Audit / traceability (RF05)
    created_by = models.ForeignKey(
        User, null=True, on_delete=models.SET_NULL, related_name='import_jobs'
    )
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    completed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = 'ingestion_import_job'
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['status', '-created_at']),
            models.Index(fields=['created_by', '-created_at']),
            models.Index(fields=['template', '-created_at']),
        ]
        verbose_name = 'Import Job'
        verbose_name_plural = 'Import Jobs'

    def __str__(self):
        return f"Job {self.id} | {self.original_filename} | {self.status}"

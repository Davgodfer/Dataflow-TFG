from django.db import models
from .import_job import ImportJob


class ImportError(models.Model):
    """
    A row-level validation or import error produced during an ImportJob.
    Stored so the user can review or download a full error report.
    """
    SEVERITY_CHOICES = [
        ('warning', 'Warning – row imported with defaults or skipped duplicate'),
        ('error',   'Error – row skipped'),
        ('fatal',   'Fatal – import aborted'),
    ]

    job = models.ForeignKey(
        ImportJob, on_delete=models.CASCADE, related_name='errors'
    )
    row_number = models.IntegerField(
        help_text="1-based row index in the source file (including header row)"
    )
    column_name = models.CharField(
        max_length=200, blank=True,
        help_text="Which source column triggered the error, if applicable"
    )
    raw_value = models.TextField(
        blank=True,
        help_text="The raw cell value that failed validation (truncated at 2000 chars)"
    )
    error_code = models.CharField(
        max_length=50,
        help_text=(
            "Machine-readable code: REQUIRED_MISSING | TYPE_MISMATCH | "
            "REGEX_FAIL | DUPLICATE | UNKNOWN"
        )
    )
    message = models.TextField(help_text="Human-readable description")
    severity = models.CharField(
        max_length=10, choices=SEVERITY_CHOICES, default='error'
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'ingestion_import_error'
        ordering = ['job', 'row_number']
        indexes = [
            models.Index(fields=['job', 'severity']),
        ]
        verbose_name = 'Import Error'
        verbose_name_plural = 'Import Errors'

    def __str__(self):
        return f"Job {self.job_id} | Row {self.row_number} | {self.error_code}"

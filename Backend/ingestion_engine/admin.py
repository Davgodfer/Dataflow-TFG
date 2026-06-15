from django.contrib import admin
from .models import (
    DatasetTemplate, TemplateField, ImportJob, ImportError, SavedColumnMapping
)


class TemplateFieldInline(admin.TabularInline):
    model = TemplateField
    extra = 0
    fields = ('order', 'source_header', 'destination_field', 'field_type', 'is_required', 'validation_rule')
    ordering = ('order',)


@admin.register(DatasetTemplate)
class DatasetTemplateAdmin(admin.ModelAdmin):
    list_display = ('name', 'target_table', 'import_strategy', 'is_active', 'created_at')
    list_filter = ('import_strategy', 'is_active')
    search_fields = ('name', 'target_table')
    inlines = [TemplateFieldInline]
    readonly_fields = ('created_at', 'updated_at', 'created_by')

    def save_model(self, request, obj, form, change):
        if not obj.pk:
            obj.created_by = request.user
        super().save_model(request, obj, form, change)


@admin.register(ImportJob)
class ImportJobAdmin(admin.ModelAdmin):
    list_display = (
        'id', 'original_filename', 'template', 'status',
        'imported_rows', 'error_rows', 'duration_seconds', 'created_by', 'created_at'
    )
    list_filter = ('status', 'template', 'file_extension')
    search_fields = ('original_filename', 'created_by__username')
    readonly_fields = (
        'id', 'created_at', 'completed_at', 'created_by',
        'column_mapping', 'extra_params',
    )

    def has_add_permission(self, request):
        return False  # Jobs are only created via the API


@admin.register(ImportError)
class ImportErrorAdmin(admin.ModelAdmin):
    list_display = ('job', 'row_number', 'column_name', 'error_code', 'severity')
    list_filter = ('severity', 'error_code')
    search_fields = ('job__original_filename', 'column_name', 'message')
    readonly_fields = ('created_at',)

    def has_add_permission(self, request):
        return False


@admin.register(SavedColumnMapping)
class SavedColumnMappingAdmin(admin.ModelAdmin):
    list_display = ('name', 'template', 'is_default', 'created_by', 'created_at')
    list_filter = ('template', 'is_default')
    search_fields = ('name', 'template__name')
    readonly_fields = ('created_at',)

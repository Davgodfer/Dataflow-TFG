from django.urls import path
from .api.views.upload_preview import UploadPreviewView
from .api.views.templates import TemplateListCreateView
from .api.views.template_fields import TemplateFieldListView
from .api.views.jobs import JobCreateView
from .api.views.job_detail import JobDetailView
from .api.views.post_validate import PostValidateView
from .api.views.history import ImportHistoryView
from .api.views.schemas import SchemaListCreateView, SchemaDetailView
from .api.views.job_link import JobLinkSchemaView
from .api.views.table_data import TableListView, TableDataView, TableKpiView
from .api.views.validation_rules import TemplateValidationRulesView, ValidationRuleDetailView
from .api.views.cross_column_rules import TemplateCrossColumnRulesView, CrossColumnRuleDetailView
from .api.views.conditional_rules import TemplateConditionalRulesView, ConditionalRuleDetailView
from .api.views.stats import StatsOverviewView, StatsTimelineView, StatsErrorsView, StatsFieldErrorsView
from .api.views.saved_charts import SavedAnalyticsChartListView, SavedAnalyticsChartDetailView

urlpatterns = [
    # Step 1: Upload file and detect headers
    path('upload-preview/', UploadPreviewView.as_view(), name='ingestion-upload-preview'),

    # Legacy template management (pre-seeded)
    path('templates/', TemplateListCreateView.as_view(), name='ingestion-templates'),
    path('templates/<int:pk>/fields/', TemplateFieldListView.as_view(), name='ingestion-template-fields'),

    path('schemas/', SchemaListCreateView.as_view(), name='ingestion-schemas'),
    path('schemas/<int:pk>/', SchemaDetailView.as_view(), name='ingestion-schema-detail'),

    path('schemas/<int:pk>/rules/', TemplateValidationRulesView.as_view(), name='ingestion-schema-rules'),
    path('validation-rules/<int:pk>/', ValidationRuleDetailView.as_view(), name='ingestion-validation-rule-detail'),

    path('schemas/<int:pk>/cross-rules/', TemplateCrossColumnRulesView.as_view(), name='ingestion-schema-cross-rules'),
    path('cross-rules/<int:pk>/', CrossColumnRuleDetailView.as_view(), name='ingestion-cross-rule-detail'),

    path('schemas/<int:pk>/conditional-rules/', TemplateConditionalRulesView.as_view(), name='ingestion-schema-conditional-rules'),
    path('conditional-rules/<int:pk>/', ConditionalRuleDetailView.as_view(), name='ingestion-conditional-rule-detail'),

    # Import jobs
    path('jobs/', JobCreateView.as_view(), name='ingestion-jobs-create'),
    path('jobs/<uuid:pk>/', JobDetailView.as_view(), name='ingestion-job-detail'),
    path('jobs/<uuid:job_id>/link/', JobLinkSchemaView.as_view(), name='ingestion-job-link'),
    path('jobs/<uuid:job_id>/post-validate/', PostValidateView.as_view(), name='ingestion-post-validate'),

    # History / traceability (RF05)
    path('history/', ImportHistoryView.as_view(), name='ingestion-history'),

    # Data viewer — list tables and query rows
    path('tables/', TableListView.as_view(), name='ingestion-table-list'),
    path('tables/<str:table_name>/data/', TableDataView.as_view(), name='ingestion-table-data'),
    path('tables/<str:table_name>/kpi/',  TableKpiView.as_view(),  name='ingestion-table-kpi'),

    path('stats/', StatsOverviewView.as_view(), name='ingestion-stats-overview'),
    path('stats/timeline/', StatsTimelineView.as_view(), name='ingestion-stats-timeline'),
    path('stats/errors/', StatsErrorsView.as_view(), name='ingestion-stats-errors'),
    path('stats/field-errors/', StatsFieldErrorsView.as_view(), name='ingestion-stats-field-errors'),

    # Saved Analytics chart configurations (user-scoped)
    path('analytics-charts/', SavedAnalyticsChartListView.as_view(), name='ingestion-analytics-charts'),
    path('analytics-charts/<int:pk>/', SavedAnalyticsChartDetailView.as_view(), name='ingestion-analytics-chart-detail'),
]

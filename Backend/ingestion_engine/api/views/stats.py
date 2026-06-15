"""
All views are read-only (GET) and build their data from Django ORM aggregations
on existing ImportJob and ImportError models. No new models required.

Authorization: authenticated users see only their own jobs. Superusers see all.
"""
from datetime import timedelta, date, datetime

from django.db.models import Count, Sum, Avg, Q
from django.db.models.functions import TruncDate, TruncWeek
from django.utils import timezone
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import permissions

from ...models.import_job import ImportJob
from ...models.import_error import ImportError as ImportErrorModel
from ...models.dataset_template import DatasetTemplate

def _job_qs(request):
    """Return the ImportJob queryset scoped to the requesting user (or all for superuser)."""
    qs = ImportJob.objects.all()
    if not request.user.is_superuser:
        qs = qs.filter(created_by=request.user)
    template_id = request.query_params.get('template_id')
    if template_id:
        qs = qs.filter(template_id=template_id)
    return qs

def _parse_last(request, default=30, max_val=365) -> int:
    try:
        val = int(request.query_params.get('last', default))
        return min(max(1, val), max_val)
    except (ValueError, TypeError):
        return default

def _parse_date_range(request, default_days=30):
    """Parse ?date_from=YYYY-MM-DD&date_to=YYYY-MM-DD, falling back to `last` days.

    Returns a tuple (since, until) as timezone-aware datetimes. The `until`
    bound includes the full end day (23:59:59). If parsing fails or both
    params are absent, the previous behaviour (`last` days back from now)
    is preserved for backward compatibility.
    """
    date_from_str = request.query_params.get('date_from')
    date_to_str   = request.query_params.get('date_to')

    def _to_aware_start(d: date):
        return timezone.make_aware(datetime.combine(d, datetime.min.time()))

    def _to_aware_end(d: date):
        return timezone.make_aware(datetime.combine(d, datetime.max.time()))

    if date_from_str or date_to_str:
        try:
            since = _to_aware_start(date.fromisoformat(date_from_str)) if date_from_str else None
            until = _to_aware_end(date.fromisoformat(date_to_str)) if date_to_str else None
            if since and until and since > until:
                since, until = until, since
            if since and not until:
                until = timezone.now()
            if until and not since:
                since = timezone.now() - timedelta(days=_parse_last(request, default_days))
            if since and until:
                return since, until
        except (ValueError, TypeError):
            pass

    last_days = _parse_last(request, default_days)
    return timezone.now() - timedelta(days=last_days), timezone.now()

class StatsOverviewView(APIView):
    """
    GET /api/ingestion/stats/

    Returns aggregated KPIs across all jobs visible to the requesting user.
    """
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        qs = _job_qs(request)

        agg = qs.aggregate(
            total_jobs=Count('id'),
            completed_jobs=Count('id', filter=Q(status='completed')),
            failed_jobs=Count('id', filter=Q(status='failed')),
            cancelled_jobs=Count('id', filter=Q(status='cancelled')),
            total_rows_imported=Sum('imported_rows'),
            total_rows_error=Sum('error_rows'),
            avg_duration=Avg('duration_seconds', filter=Q(status='completed')),
        )

        total_imported = agg['total_rows_imported'] or 0
        total_error = agg['total_rows_error'] or 0
        total_processed = total_imported + total_error
        avg_error_rate = (
            round(total_error / total_processed * 100, 2) if total_processed else 0.0
        )

        active_templates = DatasetTemplate.objects.count()
        if not request.user.is_superuser:
            active_templates = (
                DatasetTemplate.objects
                .filter(jobs__created_by=request.user)
                .distinct()
                .count()
            )

        return Response({
            'total_jobs': agg['total_jobs'],
            'completed_jobs': agg['completed_jobs'],
            'failed_jobs': agg['failed_jobs'],
            'cancelled_jobs': agg['cancelled_jobs'],
            'total_rows_imported': total_imported,
            'avg_error_rate_pct': avg_error_rate,
            'avg_duration_seconds': round(agg['avg_duration'] or 0, 2),
            'active_templates': active_templates,
        })

class StatsTimelineView(APIView):
    """
    GET /api/ingestion/stats/timeline/?period=day&last=30

    Returns the number of jobs and imported rows grouped by day or week.

    Query params:
        period: 'day' (default) or 'week'
        last:   number of days to look back (default 30, max 365)
    """
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        period = request.query_params.get('period', 'day')
        since, until = _parse_date_range(request)

        qs = _job_qs(request).filter(created_at__gte=since, created_at__lte=until)

        trunc_fn = TruncWeek if period == 'week' else TruncDate

        rows = (
            qs
            .annotate(period_date=trunc_fn('created_at'))
            .values('period_date')
            .annotate(
                jobs=Count('id'),
                rows_imported=Sum('imported_rows'),
                rows_error=Sum('error_rows'),
            )
            .order_by('period_date')
        )

        def _to_date_str(val):
            if val is None:
                return None
            if hasattr(val, 'date'):
                return val.date().isoformat()
            return val.isoformat()

        results = [
            {
                'date': _to_date_str(r['period_date']),
                'jobs': r['jobs'],
                'rows_imported': r['rows_imported'] or 0,
                'rows_error': r['rows_error'] or 0,
            }
            for r in rows
        ]

        return Response({
            'period': period,
            'date_from': since.date().isoformat(),
            'date_to': until.date().isoformat(),
            'results': results,
        })

class StatsErrorsView(APIView):
    """
    GET /api/ingestion/stats/errors/?last=30

    Returns a frequency distribution of error_codes across visible jobs.

    Query params:
        last: number of days to look back (default 30, max 365)
    """
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        since, until = _parse_date_range(request)

        job_ids = _job_qs(request).filter(
            created_at__gte=since, created_at__lte=until
        ).values_list('id', flat=True)

        rows = (
            ImportErrorModel.objects
            .filter(job_id__in=job_ids)
            .values('error_code')
            .annotate(count=Count('id'))
            .order_by('-count')
        )

        results = [
            {'error_code': r['error_code'], 'count': r['count']}
            for r in rows
        ]

        return Response({
            'date_from': since.date().isoformat(),
            'date_to': until.date().isoformat(),
            'results': results,
        })

class StatsFieldErrorsView(APIView):
    """
    GET /api/ingestion/stats/field-errors/?last=30&template_id=N

    Accepts optional ?template_id=N to restrict to a single template.

    Query params:
        last:        number of days to look back (default 30, max 365)
        template_id: optional — restricts to jobs of this template
"""
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        since, until = _parse_date_range(request)

        jobs = _job_qs(request).filter(created_at__gte=since, created_at__lte=until)

        rows = (
            ImportErrorModel.objects
            .filter(job__in=jobs)
            .exclude(column_name='')
            .values('column_name')
            .annotate(count=Count('id'))
            .order_by('-count')[:20]
        )

        results = [
            {'field_name': r['column_name'], 'count': r['count']}
            for r in rows
        ]

        return Response({
            'date_from': since.date().isoformat(),
            'date_to': until.date().isoformat(),
            'results': results,
        })

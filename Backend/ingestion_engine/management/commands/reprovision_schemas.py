"""
Management command: reprovision_schemas
=======================================
Regenerates the merge stored procedure for all (or specific) dynamic schemas.
Run this after updating table_provisioning.py to apply the new procedure SQL
to schemas that were created before the update.

Usage:
    python manage.py reprovision_schemas               # all dynamic schemas
    python manage.py reprovision_schemas --name alumnos  # only that schema
"""
from django.core.management.base import BaseCommand
from ingestion_engine.models.dataset_template import DatasetTemplate
from ingestion_engine.services.table_provisioning import TableProvisioningService


class Command(BaseCommand):
    help = 'Regenerates PostgreSQL merge procedures for all dynamic schemas.'

    def add_arguments(self, parser):
        parser.add_argument(
            '--name',
            type=str,
            default=None,
            help='Regenerate only the schema with this table_name.',
        )

    def handle(self, *args, **options):
        qs = DatasetTemplate.objects.exclude(table_name='').filter(is_active=True)
        if options['name']:
            qs = qs.filter(table_name=options['name'])

        if not qs.exists():
            self.stdout.write(self.style.WARNING('No matching schemas found.'))
            return

        provisioner = TableProvisioningService()
        ok = 0
        for template in qs:
            try:
                provisioner.provision(template)
                self.stdout.write(
                    self.style.SUCCESS(f'  OK {template.name} ({template.table_name})')
                )
                ok += 1
            except Exception as e:
                self.stdout.write(
                    self.style.ERROR(f'  FAIL {template.name} ({template.table_name}): {e}')
                )

        self.stdout.write(f'Done. {ok}/{qs.count()} schemas reprovisioned.')

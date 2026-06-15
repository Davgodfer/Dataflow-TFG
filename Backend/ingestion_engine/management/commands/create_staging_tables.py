"""
Creates the raw PostgreSQL staging tables used by the ingestion engine.
These tables are NOT managed by Django migrations (they are bulk-import targets).

Usage:
    python manage.py create_staging_tables
    python manage.py create_staging_tables --drop  # drop & recreate
"""
from django.core.management.base import BaseCommand
from django.db import connection

STAGING_TABLES = [
    {
        'name': 'EstructuraSNT_staging',
        'columns': [
            ('part_number',    'VARCHAR(200) NOT NULL'),
            ('Programa_codigo','VARCHAR(200)'),
            ('pn_componente',  'VARCHAR(200) NOT NULL'),
            ('cpath',          'TEXT NOT NULL'),
            ('nivel',          'INTEGER NOT NULL'),
        ],
    },
    {
        'name': 'Asociacion_Staging',
        'columns': [
            ('mod',        'VARCHAR(200) NOT NULL'),
            ('efectividad','VARCHAR(200)'),
            ('version',    'VARCHAR(200)'),
        ],
    },
    {
        'name': 'MasterControl_Staging',
        'columns': [
            ('l1',     'VARCHAR(200) NOT NULL'),
            ('tag',    'VARCHAR(200) NOT NULL'),
            ('estado', 'INTEGER NOT NULL'),
        ],
    },
]


class Command(BaseCommand):
    help = 'Creates raw staging tables used by the ingestion engine'

    def add_arguments(self, parser):
        parser.add_argument(
            '--drop',
            action='store_true',
            help='Drop existing staging tables before recreating them',
        )

    def handle(self, *args, **options):
        with connection.cursor() as cur:
            for table in STAGING_TABLES:
                name = table['name']

                if options['drop']:
                    cur.execute(f'DROP TABLE IF EXISTS "{name}";')
                    self.stdout.write(self.style.WARNING(f'  Dropped: {name}'))

                cols = ',\n    '.join(
                    f'"{col}" {dtype}' for col, dtype in table['columns']
                )
                cur.execute(f'''
                    CREATE TABLE IF NOT EXISTS "{name}" (
                        id SERIAL PRIMARY KEY,
                        {cols}
                    );
                ''')
                self.stdout.write(self.style.SUCCESS(f'  OK: {name}'))

        self.stdout.write(self.style.SUCCESS('Staging tables ready.'))

from django.apps import AppConfig


class IngestionEngineConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'ingestion_engine'
    verbose_name = 'Universal Data Ingestion Engine'

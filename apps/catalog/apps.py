from django.apps import AppConfig


class CatalogConfig(AppConfig):
    """App configuration for product catalog, categories, and images."""

    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.catalog"
    verbose_name = "Catalog"

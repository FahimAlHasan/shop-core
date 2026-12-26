from django.apps import AppConfig


class ApiConfig(AppConfig):
    """App configuration for the versioned Django REST Framework API."""

    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.api"
    verbose_name = "REST API"

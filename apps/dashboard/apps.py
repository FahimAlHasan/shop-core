from django.apps import AppConfig


class DashboardConfig(AppConfig):
    """App configuration for the store administration and analytics dashboard."""

    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.dashboard"
    verbose_name = "Dashboard"

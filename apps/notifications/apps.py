from django.apps import AppConfig


class NotificationsConfig(AppConfig):
    """App configuration for transactional emails, low-stock alerts, and support."""

    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.notifications"
    verbose_name = "Notifications"

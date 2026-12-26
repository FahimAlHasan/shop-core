from django.apps import AppConfig


class OrdersConfig(AppConfig):
    """App configuration for checkout, orders, and inventory transitions."""

    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.orders"
    verbose_name = "Orders"

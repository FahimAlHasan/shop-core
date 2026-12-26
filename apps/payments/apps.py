from django.apps import AppConfig


class PaymentsConfig(AppConfig):
    """App configuration for Cash on Delivery and SSLCommerz payments."""

    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.payments"
    verbose_name = "Payments"

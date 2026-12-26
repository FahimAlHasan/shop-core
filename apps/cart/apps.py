from django.apps import AppConfig


class CartConfig(AppConfig):
    """App configuration for persistent shopping carts."""

    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.cart"
    verbose_name = "Cart"

    def ready(self) -> None:
        # Register login signal receiver to merge guest session carts.
        import apps.cart.signals  # noqa: F401

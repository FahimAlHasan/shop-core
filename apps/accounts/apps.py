from django.apps import AppConfig


class AccountsConfig(AppConfig):
    """App configuration for user accounts, authentication, and addresses."""

    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.accounts"
    verbose_name = "Accounts"

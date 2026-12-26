from django.apps import AppConfig


class ReviewsConfig(AppConfig):
    """App configuration for customer wishlists, ratings, and verified reviews."""

    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.reviews"
    verbose_name = "Reviews & Wishlist"

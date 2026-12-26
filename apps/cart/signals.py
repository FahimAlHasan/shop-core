"""Signal handlers for cart lifecycle events."""

from django.contrib.auth.signals import user_logged_in
from django.dispatch import receiver

from apps.cart.services import merge_guest_cart_into_user_cart


@receiver(user_logged_in)
def handle_user_logged_in(sender, request, user, **kwargs) -> None:
    """Merge a guest session cart into the user's persistent cart on login."""
    if request is not None:
        merge_guest_cart_into_user_cart(request, user)

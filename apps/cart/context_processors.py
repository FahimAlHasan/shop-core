"""Template context processors for the shopping cart."""

from django.db.models import Sum
from django.http import HttpRequest

from apps.cart.services import get_existing_cart


def cart_summary(request: HttpRequest) -> dict[str, int]:
    """Expose cart_item_count in every template without creating empty carts."""
    cart = get_existing_cart(request)
    if not cart:
        return {"cart_item_count": 0}
    total = cart.items.aggregate(total=Sum("quantity"))["total"] or 0
    return {"cart_item_count": total}

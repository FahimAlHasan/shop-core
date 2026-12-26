"""Business logic helpers for verified purchases and rating aggregates."""

from django.db.models import Avg, Count

from apps.orders.models import Order, OrderItem
from apps.reviews.models import Review

VERIFIED_ORDER_STATUSES = {
    Order.Status.PAID,
    Order.Status.SHIPPED,
    Order.Status.DELIVERED,
}


def has_verified_purchase(user, product) -> bool:
    """Return True if user has a paid, shipped, or delivered order for product."""
    if not user.is_authenticated:
        return False
    return OrderItem.objects.filter(
        order__user=user,
        order__status__in=VERIFIED_ORDER_STATUSES,
        product=product,
    ).exists()


def get_product_rating_summary(product) -> dict[str, float | int | None]:
    """Compute average rating and review count using a single SQL aggregate."""
    agg = Review.objects.filter(product=product, is_approved=True).aggregate(
        average=Avg("rating"),
        count=Count("id"),
    )
    avg = agg["average"]
    return {
        "average": round(float(avg), 1) if avg is not None else None,
        "count": agg["count"] or 0,
    }

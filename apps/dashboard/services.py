"""Aggregation services for administration analytics and inventory alerts."""

from datetime import timedelta
from decimal import Decimal

from django.db.models import Count, Sum
from django.db.models.functions import TruncDate
from django.utils import timezone

from apps.accounts.models import User
from apps.catalog.models import Product
from apps.orders.models import Order
from apps.reviews.models import Review

LOW_STOCK_THRESHOLD = 5
REVENUE_ORDER_STATUSES = (
    Order.Status.PAID,
    Order.Status.SHIPPED,
    Order.Status.DELIVERED,
)


def get_sales_series(days: int = 7) -> list[dict[str, object]]:
    """Return daily revenue and order count for the past `days` days.

    Uses PostgreSQL TruncDate aggregation so we fetch at most `days` summary rows
    instead of loading every Order object into Python memory.
    """
    today = timezone.localdate()
    start_date = today - timedelta(days=days - 1)

    rows = (
        Order.objects.filter(
            status__in=REVENUE_ORDER_STATUSES,
            created_at__date__gte=start_date,
        )
        .annotate(day=TruncDate("created_at"))
        .values("day")
        .annotate(revenue=Sum("total"), orders=Count("id"))
        .order_by("day")
    )
    by_day = {
        row["day"]: {
            "revenue": row["revenue"] or Decimal("0.00"),
            "orders": row["orders"] or 0,
        }
        for row in rows
    }

    series: list[dict[str, object]] = []
    for offset in range(days):
        day = start_date + timedelta(days=offset)
        entry = by_day.get(day, {"revenue": Decimal("0.00"), "orders": 0})
        series.append(
            {
                "label": day.strftime("%b %d"),
                "revenue": float(entry["revenue"]),
                "orders": int(entry["orders"]),
            }
        )
    return series


def get_dashboard_overview() -> dict[str, object]:
    """Gather KPI metrics, status breakdown, low-stock items, and sales chart data."""
    revenue_agg = Order.objects.filter(status__in=REVENUE_ORDER_STATUSES).aggregate(
        total_revenue=Sum("total"),
        paid_order_count=Count("id"),
    )
    status_rows = (
        Order.objects.values("status").annotate(count=Count("id")).order_by("status")
    )
    status_counts = {row["status"]: row["count"] for row in status_rows}
    status_breakdown = [
        {
            "value": value,
            "label": label,
            "count": status_counts.get(value, 0),
        }
        for value, label in Order.Status.choices
    ]

    low_stock_products = list(
        Product.objects.filter(is_active=True, stock__lte=LOW_STOCK_THRESHOLD)
        .select_related("category")
        .order_by("stock", "name")[:8]
    )
    recent_orders = list(
        Order.objects.select_related("user").order_by("-created_at")[:5]
    )

    return {
        "total_revenue": revenue_agg["total_revenue"] or Decimal("0.00"),
        "paid_order_count": revenue_agg["paid_order_count"] or 0,
        "total_orders": sum(status_counts.values()),
        "total_customers": User.objects.filter(role=User.Role.CUSTOMER).count(),
        "total_products": Product.objects.count(),
        "pending_reviews_count": Review.objects.filter(is_approved=False).count(),
        "low_stock_threshold": LOW_STOCK_THRESHOLD,
        "low_stock_products": low_stock_products,
        "recent_orders": recent_orders,
        "status_breakdown": status_breakdown,
        "sales_series": get_sales_series(days=7),
    }

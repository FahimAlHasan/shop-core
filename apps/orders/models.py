"""Database models for customer orders and immutable line-item snapshots."""

import uuid

from django.conf import settings
from django.db import models
from django.db.models import Q
from django.urls import reverse
from django.utils import timezone

from apps.catalog.models import Product


def generate_order_number() -> str:
    """Generate a unique, readable order reference (not a sequential DB PK)."""
    date_part = timezone.now().strftime("%Y%m%d")
    random_part = uuid.uuid4().hex[:8].upper()
    return f"ORD-{date_part}-{random_part}"


class Order(models.Model):
    """Customer order storing shipping address and pricing snapshots.

    Copying the shipping address and item prices at checkout ensures future
    address deletions or catalog price changes never alter past orders.
    """

    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        PAID = "paid", "Paid"
        SHIPPED = "shipped", "Shipped"
        DELIVERED = "delivered", "Delivered"
        CANCELLED = "cancelled", "Cancelled"

    # Explicit state machine defining valid order lifecycle transitions.
    ALLOWED_STATUS_TRANSITIONS: dict[str, set[str]] = {
        Status.PENDING: {Status.PAID, Status.SHIPPED, Status.CANCELLED},
        Status.PAID: {Status.SHIPPED, Status.CANCELLED},
        Status.SHIPPED: {Status.DELIVERED},
        Status.DELIVERED: set(),
        Status.CANCELLED: set(),
    }

    order_number = models.CharField(
        max_length=32,
        unique=True,
        editable=False,
        default=generate_order_number,
        db_index=True,
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="orders",
    )
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.PENDING,
        db_index=True,
    )

    # Shipping address snapshot captured at checkout time
    shipping_full_name = models.CharField(max_length=120)
    shipping_phone = models.CharField(max_length=20)
    shipping_street_address = models.CharField(max_length=255)
    shipping_city = models.CharField(max_length=100)
    shipping_state_or_division = models.CharField(max_length=100, blank=True)
    shipping_postal_code = models.CharField(max_length=20)
    shipping_country = models.CharField(max_length=100)

    # Server-calculated monetary totals
    subtotal = models.DecimalField(max_digits=10, decimal_places=2)
    shipping_cost = models.DecimalField(max_digits=10, decimal_places=2)
    total = models.DecimalField(max_digits=10, decimal_places=2)

    notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.CheckConstraint(
                condition=Q(subtotal__gte=0)
                & Q(shipping_cost__gte=0)
                & Q(total__gte=0),
                name="order_totals_non_negative",
            )
        ]

    @property
    def can_be_cancelled(self) -> bool:
        """Customers may cancel orders only before they are shipped."""
        return self.status in {self.Status.PENDING, self.Status.PAID}

    @property
    def next_allowed_statuses(self) -> list[str]:
        return sorted(self.ALLOWED_STATUS_TRANSITIONS.get(self.status, set()))

    def get_absolute_url(self) -> str:
        return reverse("orders:detail", kwargs={"order_number": self.order_number})

    def formatted_shipping_address(self) -> str:
        parts = [
            self.shipping_street_address,
            self.shipping_city,
            self.shipping_state_or_division,
            self.shipping_postal_code,
            self.shipping_country,
        ]
        return ", ".join(part for part in parts if part)

    def __str__(self) -> str:
        return f"{self.order_number} ({self.get_status_display()})"


class OrderItem(models.Model):
    """Immutable snapshot of a product purchased inside an order."""

    order = models.ForeignKey(
        Order,
        on_delete=models.CASCADE,
        related_name="items",
    )
    product = models.ForeignKey(
        Product,
        on_delete=models.PROTECT,
        related_name="order_items",
    )
    product_name = models.CharField(max_length=200)
    product_sku = models.CharField(max_length=64)
    unit_price = models.DecimalField(max_digits=10, decimal_places=2)
    quantity = models.PositiveIntegerField()
    line_total = models.DecimalField(max_digits=10, decimal_places=2)

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=Q(quantity__gte=1)
                & Q(unit_price__gte=0)
                & Q(line_total__gte=0),
                name="order_item_values_valid",
            )
        ]

    def __str__(self) -> str:
        return f"{self.quantity} x {self.product_name} ({self.order.order_number})"

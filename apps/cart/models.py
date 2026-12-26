"""Database models for guest and authenticated shopping carts."""

from decimal import Decimal

from django.conf import settings
from django.db import models
from django.db.models import Q

from apps.catalog.models import Product


class Cart(models.Model):
    """Persistent shopping cart linked to either a user or a guest session.

    All totals are calculated dynamically on the server from current Product
    prices so client-side tampering can never affect order pricing.
    """

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="cart",
    )
    session_key = models.CharField(
        max_length=40,
        null=True,
        blank=True,
        unique=True,
        db_index=True,
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    @property
    def total_items(self) -> int:
        return sum(item.quantity for item in self.items.all())

    @property
    def subtotal(self) -> Decimal:
        return sum(
            (item.line_total for item in self.items.all()),
            Decimal("0.00"),
        )

    def __str__(self) -> str:
        owner = self.user.username if self.user else f"session:{self.session_key}"
        return f"Cart({owner})"


class CartItem(models.Model):
    """A single product line inside a shopping cart."""

    cart = models.ForeignKey(
        Cart,
        on_delete=models.CASCADE,
        related_name="items",
    )
    product = models.ForeignKey(
        Product,
        on_delete=models.CASCADE,
        related_name="cart_items",
    )
    quantity = models.PositiveIntegerField(default=1)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["created_at", "id"]
        constraints = [
            models.UniqueConstraint(
                fields=["cart", "product"],
                name="unique_cart_product",
            ),
            models.CheckConstraint(
                condition=Q(quantity__gte=1),
                name="cart_item_quantity_gte_1",
            ),
        ]

    @property
    def line_total(self) -> Decimal:
        """Server-computed line total using the authoritative product price."""
        return self.product.price * self.quantity

    @property
    def is_available_for_quantity(self) -> bool:
        """Return False if product became inactive or stock dropped below quantity."""
        return (
            self.product.is_active
            and self.product.category.is_active
            and self.quantity <= self.product.stock
        )

    def __str__(self) -> str:
        return f"{self.quantity} x {self.product.name}"

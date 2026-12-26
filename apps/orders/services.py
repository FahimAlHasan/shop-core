"""Transactional order creation, cancellation, and status transition services."""

from decimal import Decimal

from django.db import transaction
from django.db.models import F

from apps.accounts.models import Address
from apps.cart.models import Cart
from apps.catalog.models import Product
from apps.notifications.services import (
    send_low_stock_alert_if_needed,
    send_order_confirmation_email,
    send_order_status_email,
)
from apps.orders.models import Order, OrderItem

# Flat shipping rate kept simple and transparent for the portfolio app.
SHIPPING_FLAT_RATE = Decimal("5.00")


class OrderError(Exception):
    """Raised when checkout, cancellation, or status transition violates rules."""


@transaction.atomic
def create_order_from_cart(user, address: Address, notes: str = "") -> Order:
    """Atomically convert a user's cart into an order and decrement stock.

    Uses select_for_update() ordered by product ID to prevent both overselling
    race conditions and database deadlocks during concurrent checkouts.
    """
    if address.user_id != user.pk:
        raise OrderError("Selected shipping address does not belong to your account.")

    cart = Cart.objects.filter(user=user).first()
    if not cart:
        raise OrderError("Your cart is empty.")

    cart_items = list(cart.items.select_related("product").order_by("product_id"))
    if not cart_items:
        raise OrderError("Your cart is empty.")

    # Lock product rows in a consistent primary-key order to avoid deadlocks.
    product_ids = [item.product_id for item in cart_items]
    locked_products = {
        product.pk: product
        for product in Product.objects.select_for_update()
        .select_related("category")
        .filter(pk__in=product_ids)
        .order_by("pk")
    }

    subtotal = Decimal("0.00")
    prepared_items: list[tuple[Product, int, Decimal]] = []

    for item in cart_items:
        product = locked_products.get(item.product_id)
        if not product or not product.is_active or not product.category.is_active:
            raise OrderError(f'"{item.product.name}" is no longer available.')
        if item.quantity < 1:
            raise OrderError(f'Invalid quantity for "{product.name}".')
        if item.quantity > product.stock:
            raise OrderError(
                f'Only {product.stock} unit(s) of "{product.name}" remain in stock.'
            )
        line_total = product.price * item.quantity
        subtotal += line_total
        prepared_items.append((product, item.quantity, line_total))

    shipping_cost = SHIPPING_FLAT_RATE
    total = subtotal + shipping_cost

    order = Order.objects.create(
        user=user,
        status=Order.Status.PENDING,
        shipping_full_name=address.full_name,
        shipping_phone=address.phone,
        shipping_street_address=address.street_address,
        shipping_city=address.city,
        shipping_state_or_division=address.state_or_division,
        shipping_postal_code=address.postal_code,
        shipping_country=address.country,
        subtotal=subtotal,
        shipping_cost=shipping_cost,
        total=total,
        notes=notes.strip(),
    )

    for product, quantity, line_total in prepared_items:
        OrderItem.objects.create(
            order=order,
            product=product,
            product_name=product.name,
            product_sku=product.sku,
            unit_price=product.price,
            quantity=quantity,
            line_total=line_total,
        )
        # Atomic SQL decrement avoids lost updates under concurrent load.
        Product.objects.filter(pk=product.pk).update(stock=F("stock") - quantity)

    cart.items.all().delete()

    # Schedule emails ONLY after the DB transaction commits successfully.
    updated_product_ids = [product.pk for product, _, _ in prepared_items]

    def _notify_after_order() -> None:
        send_order_confirmation_email(order)
        for updated_product in Product.objects.filter(pk__in=updated_product_ids):
            send_low_stock_alert_if_needed(updated_product)

    transaction.on_commit(_notify_after_order)
    return order


@transaction.atomic
def cancel_order(order: Order, actor, is_admin: bool = False) -> Order:
    """Cancel an eligible order and atomically restore its product inventory."""
    locked_order = Order.objects.select_for_update().get(pk=order.pk)

    if locked_order.user_id != actor.pk and not is_admin:
        raise OrderError("You do not have permission to cancel this order.")

    if not locked_order.can_be_cancelled:
        raise OrderError(
            f"Orders with status '{locked_order.get_status_display()}' cannot be cancelled."
        )

    locked_order.status = Order.Status.CANCELLED
    locked_order.save(update_fields=["status", "updated_at"])

    # Restore stock for every line item atomically.
    for item in locked_order.items.all():
        Product.objects.filter(pk=item.product_id).update(
            stock=F("stock") + item.quantity
        )

    transaction.on_commit(lambda: send_order_status_email(locked_order))
    return locked_order


@transaction.atomic
def transition_order_status(order: Order, new_status: str, actor) -> Order:
    """Advance an order along the allowed status state machine (admin action)."""
    locked_order = Order.objects.select_for_update().get(pk=order.pk)
    allowed = Order.ALLOWED_STATUS_TRANSITIONS.get(locked_order.status, set())

    if new_status not in allowed:
        raise OrderError(
            f"Cannot change order status from '{locked_order.status}' to '{new_status}'."
        )

    if new_status == Order.Status.CANCELLED:
        return cancel_order(locked_order, actor=actor, is_admin=True)

    locked_order.status = new_status
    locked_order.save(update_fields=["status", "updated_at"])
    transaction.on_commit(lambda: send_order_status_email(locked_order))
    return locked_order

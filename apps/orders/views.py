"""Views for checkout, order history, order details, cancellation, and status updates."""

from decimal import Decimal

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import Http404, HttpRequest, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from apps.accounts.models import Address
from apps.accounts.permissions import admin_required
from apps.cart.services import get_cart_items_queryset, get_existing_cart
from apps.orders.models import Order
from apps.orders.services import (
    SHIPPING_FLAT_RATE,
    OrderError,
    cancel_order,
    create_order_from_cart,
    transition_order_status,
)


@login_required
def checkout_view(request: HttpRequest) -> HttpResponse:
    """Show checkout summary and create an order atomically on POST."""
    cart = get_existing_cart(request)
    items = list(get_cart_items_queryset(cart)) if cart else []
    if not items:
        messages.warning(
            request, "Your cart is empty. Add products before checking out."
        )
        return redirect("catalog:product_list")

    addresses = list(request.user.addresses.all())
    subtotal = sum((item.line_total for item in items), Decimal("0.00"))
    shipping_cost = SHIPPING_FLAT_RATE
    total = subtotal + shipping_cost

    if request.method == "POST":
        address_id = request.POST.get("address_id")
        notes = request.POST.get("notes", "")
        # Strict ownership check: a customer can only select their own address.
        address = Address.objects.filter(pk=address_id, user=request.user).first()
        if not address:
            messages.error(request, "Please select a valid shipping address.")
            return redirect("orders:checkout")

        try:
            order = create_order_from_cart(request.user, address, notes=notes)
        except OrderError as exc:
            messages.error(request, str(exc))
            return redirect("cart:detail")

        messages.success(request, f"Order {order.order_number} placed successfully!")
        return redirect("orders:detail", order_number=order.order_number)

    return render(
        request,
        "orders/checkout.html",
        {
            "items": items,
            "addresses": addresses,
            "subtotal": subtotal,
            "shipping_cost": shipping_cost,
            "total": total,
        },
    )


@login_required
def order_list_view(request: HttpRequest) -> HttpResponse:
    """List the logged-in customer's orders."""
    orders = Order.objects.filter(user=request.user).prefetch_related("items")
    return render(request, "orders/order_list.html", {"orders": orders})


@login_required
def order_detail_view(request: HttpRequest, order_number: str) -> HttpResponse:
    """Display order details while preventing IDOR across customers."""
    order = get_object_or_404(
        Order.objects.select_related("user").prefetch_related("items"),
        order_number=order_number,
    )
    # Return 404 rather than 403 so other customers cannot probe valid order numbers.
    if order.user_id != request.user.pk and not request.user.is_admin_role:
        raise Http404("Order not found.")

    return render(
        request,
        "orders/order_detail.html",
        {"order": order, "items": order.items.all()},
    )


@login_required
@require_POST
def order_cancel_view(request: HttpRequest, order_number: str) -> HttpResponse:
    """Allow a customer (or admin) to cancel an eligible order (POST only)."""
    order = get_object_or_404(Order, order_number=order_number)
    is_admin = request.user.is_admin_role
    if order.user_id != request.user.pk and not is_admin:
        raise Http404("Order not found.")

    try:
        cancel_order(order, actor=request.user, is_admin=is_admin)
        messages.success(
            request,
            f"Order {order.order_number} has been cancelled and stock restored.",
        )
    except OrderError as exc:
        messages.error(request, str(exc))

    return redirect("orders:detail", order_number=order.order_number)


@admin_required
@require_POST
def order_update_status_view(request: HttpRequest, order_number: str) -> HttpResponse:
    """Admin-only POST view to transition an order's lifecycle status."""
    order = get_object_or_404(Order, order_number=order_number)
    new_status = request.POST.get("status", "").strip()

    try:
        transition_order_status(order, new_status=new_status, actor=request.user)
        messages.success(request, f"Order status updated to {new_status}.")
    except OrderError as exc:
        messages.error(request, str(exc))

    return redirect("orders:detail", order_number=order.order_number)

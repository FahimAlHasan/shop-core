"""Views for viewing and mutating the shopping cart (HTML + Fetch API JSON)."""

from decimal import Decimal

from django.contrib import messages
from django.http import HttpRequest, HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from apps.cart.services import (
    CartError,
    add_item_to_cart,
    get_cart_items_queryset,
    get_existing_cart,
    get_or_create_cart,
    parse_quantity,
    remove_cart_item,
    serialize_cart,
    update_cart_item_quantity,
)
from apps.catalog.models import Product


def _wants_json(request: HttpRequest) -> bool:
    """Detect Fetch API / AJAX requests expecting a JSON response."""
    return request.headers.get(
        "X-Requested-With"
    ) == "XMLHttpRequest" or "application/json" in request.headers.get("Accept", "")


def cart_detail_view(request: HttpRequest) -> HttpResponse:
    """Display the user's or guest's cart with server-calculated totals."""
    cart = get_existing_cart(request)
    items = list(get_cart_items_queryset(cart)) if cart else []
    subtotal = sum((item.line_total for item in items), Decimal("0.00"))
    has_unavailable_items = any(not item.is_available_for_quantity for item in items)
    return render(
        request,
        "cart/cart_detail.html",
        {
            "cart": cart,
            "items": items,
            "subtotal": subtotal,
            "has_unavailable_items": has_unavailable_items,
        },
    )


@require_POST
def cart_add_view(request: HttpRequest, product_id: int) -> HttpResponse:
    """Add a product to the cart. Ignores any client-submitted price or total."""
    product = get_object_or_404(
        Product.objects.select_related("category"),
        pk=product_id,
    )
    cart = get_or_create_cart(request)

    try:
        quantity = parse_quantity(request.POST.get("quantity", 1))
        add_item_to_cart(cart, product, quantity)
    except CartError as exc:
        if _wants_json(request):
            return JsonResponse(
                {"error": str(exc), "cart": serialize_cart(cart)}, status=400
            )
        messages.error(request, str(exc))
        return redirect(
            product.get_absolute_url()
            if product.is_active and product.category.is_active
            else "catalog:product_list"
        )

    if _wants_json(request):
        return JsonResponse(
            {
                "message": f'Added "{product.name}" to your cart.',
                "cart": serialize_cart(cart),
            }
        )
    messages.success(request, f'Added "{product.name}" to your cart.')
    return redirect("cart:detail")


@require_POST
def cart_update_view(request: HttpRequest, product_id: int) -> HttpResponse:
    """Update a cart item's quantity (0 removes it). All totals recomputed server-side."""
    cart = get_or_create_cart(request)

    try:
        quantity = parse_quantity(request.POST.get("quantity"), allow_zero=True)
        updated_item = update_cart_item_quantity(cart, product_id, quantity)
    except CartError as exc:
        if _wants_json(request):
            return JsonResponse(
                {"error": str(exc), "cart": serialize_cart(cart)}, status=400
            )
        messages.error(request, str(exc))
        return redirect("cart:detail")

    msg = "Cart updated." if updated_item else "Item removed from your cart."
    if _wants_json(request):
        return JsonResponse({"message": msg, "cart": serialize_cart(cart)})
    messages.success(request, msg)
    return redirect("cart:detail")


@require_POST
def cart_remove_view(request: HttpRequest, product_id: int) -> HttpResponse:
    """Remove a product from the cart (POST only)."""
    cart = get_or_create_cart(request)
    removed = remove_cart_item(cart, product_id)
    msg = "Item removed from your cart." if removed else "Item was not in your cart."

    if _wants_json(request):
        return JsonResponse({"message": msg, "cart": serialize_cart(cart)})
    messages.success(request, msg)
    return redirect("cart:detail")

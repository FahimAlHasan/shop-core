"""Business logic for cart retrieval, mutation, stock checks, and merging."""

from decimal import Decimal

from django.db import transaction
from django.http import HttpRequest

from apps.cart.models import Cart, CartItem
from apps.catalog.models import Product

GUEST_CART_SESSION_KEY = "guest_cart_id"


class CartError(Exception):
    """Raised when a cart operation violates business or stock rules."""


def get_existing_cart(request: HttpRequest) -> Cart | None:
    """Return the user's or session's cart without creating one unnecessarily."""
    if request.user.is_authenticated:
        return Cart.objects.filter(user=request.user).first()
    session_key = request.session.session_key
    if not session_key:
        return None
    return Cart.objects.filter(session_key=session_key, user__isnull=True).first()


def get_or_create_cart(request: HttpRequest) -> Cart:
    """Fetch or create a persistent cart for the current user or guest session."""
    if request.user.is_authenticated:
        cart, _ = Cart.objects.get_or_create(user=request.user)
        return cart

    if not request.session.session_key:
        request.session.create()
    cart, _ = Cart.objects.get_or_create(
        session_key=request.session.session_key,
        user__isnull=True,
    )
    # Remember the guest cart ID in session data so it survives login key rotation.
    request.session[GUEST_CART_SESSION_KEY] = cart.pk
    return cart


def parse_quantity(raw_value: str | int | None, allow_zero: bool = False) -> int:
    """Parse and validate a cart item quantity strictly on the server."""
    try:
        quantity = int(raw_value)  # type: ignore[arg-type]
    except (TypeError, ValueError) as exc:
        raise CartError("Please enter a valid whole number for quantity.") from exc

    minimum = 0 if allow_zero else 1
    if quantity < minimum:
        raise CartError(f"Quantity must be at least {minimum}.")
    return quantity


def _validate_product_available(product: Product, desired_quantity: int) -> None:
    if not product.is_active or not product.category.is_active:
        raise CartError(f'"{product.name}" is currently unavailable.')
    if product.stock <= 0:
        raise CartError(f'"{product.name}" is out of stock.')
    if desired_quantity > product.stock:
        raise CartError(
            f'Only {product.stock} unit(s) of "{product.name}" are available.'
        )


@transaction.atomic
def add_item_to_cart(cart: Cart, product: Product, quantity: int = 1) -> CartItem:
    """Add quantity of product to cart while enforcing active status and stock."""
    if quantity < 1:
        raise CartError("Quantity must be at least 1.")

    item = CartItem.objects.filter(cart=cart, product=product).first()
    new_quantity = (item.quantity if item else 0) + quantity
    _validate_product_available(product, new_quantity)

    if item:
        item.quantity = new_quantity
        item.save(update_fields=["quantity", "updated_at"])
        return item

    return CartItem.objects.create(cart=cart, product=product, quantity=new_quantity)


@transaction.atomic
def update_cart_item_quantity(
    cart: Cart, product_id: int, quantity: int
) -> CartItem | None:
    """Set an exact item quantity (0 removes the item). Rejects invalid stock."""
    item = (
        CartItem.objects.select_related("product", "product__category")
        .filter(cart=cart, product_id=product_id)
        .first()
    )
    if not item:
        raise CartError("Item not found in your cart.")

    if quantity <= 0:
        item.delete()
        return None

    _validate_product_available(item.product, quantity)
    item.quantity = quantity
    item.save(update_fields=["quantity", "updated_at"])
    return item


@transaction.atomic
def remove_cart_item(cart: Cart, product_id: int) -> bool:
    """Remove a product from the cart. Returns True if an item was deleted."""
    deleted_count, _ = CartItem.objects.filter(
        cart=cart, product_id=product_id
    ).delete()
    return deleted_count > 0


@transaction.atomic
def merge_guest_cart_into_user_cart(request: HttpRequest, user) -> None:
    """Merge any guest session cart items into the authenticated user's cart."""
    guest_cart_id = request.session.pop(GUEST_CART_SESSION_KEY, None)
    if not guest_cart_id:
        return

    guest_cart = (
        Cart.objects.filter(pk=guest_cart_id, user__isnull=True)
        .prefetch_related("items__product__category")
        .first()
    )
    if not guest_cart:
        return

    user_cart, _ = Cart.objects.get_or_create(user=user)
    for guest_item in guest_cart.items.all():
        product = guest_item.product
        if (
            not product.is_active
            or not product.category.is_active
            or product.stock <= 0
        ):
            continue
        existing = CartItem.objects.filter(cart=user_cart, product=product).first()
        merged_qty = (existing.quantity if existing else 0) + guest_item.quantity
        # Cap merged quantity at current available stock so login never fails.
        capped_qty = min(merged_qty, product.stock)
        if existing:
            existing.quantity = capped_qty
            existing.save(update_fields=["quantity", "updated_at"])
        else:
            CartItem.objects.create(
                cart=user_cart, product=product, quantity=capped_qty
            )

    guest_cart.delete()


def get_cart_items_queryset(cart: Cart):
    """Fetch cart items with related product, category, and images (no N+1)."""
    return cart.items.select_related("product", "product__category").prefetch_related(
        "product__images"
    )


def serialize_cart(cart: Cart) -> dict:
    """Return a JSON-safe summary computed strictly on the server."""
    items = list(get_cart_items_queryset(cart))
    subtotal = sum((item.line_total for item in items), Decimal("0.00"))
    return {
        "item_count": sum(item.quantity for item in items),
        "subtotal": f"{subtotal:.2f}",
        "items": [
            {
                "product_id": item.product_id,
                "quantity": item.quantity,
                "unit_price": f"{item.product.price:.2f}",
                "line_total": f"{item.line_total:.2f}",
                "available": item.is_available_for_quantity,
            }
            for item in items
        ],
    }

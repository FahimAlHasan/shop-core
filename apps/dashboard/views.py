"""Admin-only views for store overview, inventory, orders, customers, and reviews."""

from django.contrib import messages
from django.db.models import Count, DecimalField, Q, Sum, Value
from django.db.models.functions import Coalesce
from django.http import HttpRequest, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from apps.accounts.models import User
from apps.accounts.permissions import admin_required
from apps.catalog.models import Category, Product
from apps.dashboard.services import (
    LOW_STOCK_THRESHOLD,
    REVENUE_ORDER_STATUSES,
    get_dashboard_overview,
)
from apps.orders.models import Order
from apps.reviews.models import Review


@admin_required
def dashboard_index_view(request: HttpRequest) -> HttpResponse:
    """Render main KPI overview, sales chart, low-stock alerts, and recent orders."""
    context = get_dashboard_overview()
    return render(request, "dashboard/index.html", context)


@admin_required
def dashboard_products_view(request: HttpRequest) -> HttpResponse:
    """Manage products and inventory levels with optional low-stock filter."""
    products = Product.objects.select_related("category").order_by("stock", "name")
    low_stock_only = request.GET.get("low_stock") == "1"
    if low_stock_only:
        products = products.filter(stock__lte=LOW_STOCK_THRESHOLD)
    return render(
        request,
        "dashboard/products.html",
        {
            "products": products,
            "low_stock_only": low_stock_only,
            "low_stock_threshold": LOW_STOCK_THRESHOLD,
        },
    )


@admin_required
@require_POST
def dashboard_product_stock_update_view(request: HttpRequest, pk: int) -> HttpResponse:
    """Quick POST-only stock update validated strictly as a non-negative integer."""
    product = get_object_or_404(Product, pk=pk)
    raw_stock = request.POST.get("stock", "").strip()
    try:
        new_stock = int(raw_stock)
    except ValueError:
        messages.error(request, "Stock must be a valid whole number.")
        return redirect("dashboard:products")

    if new_stock < 0:
        messages.error(request, "Stock cannot be negative.")
        return redirect("dashboard:products")

    product.stock = new_stock
    product.save(update_fields=["stock", "updated_at"])
    messages.success(request, f'Updated stock for "{product.name}" to {new_stock}.')
    return redirect("dashboard:products")


@admin_required
def dashboard_categories_view(request: HttpRequest) -> HttpResponse:
    """List categories with aggregated product counts."""
    categories = (
        Category.objects.select_related("parent")
        .annotate(product_count=Count("products"))
        .order_by("name")
    )
    return render(request, "dashboard/categories.html", {"categories": categories})


@admin_required
def dashboard_customers_view(request: HttpRequest) -> HttpResponse:
    """List customer accounts with order counts and total revenue (no secrets)."""
    customers = (
        User.objects.filter(role=User.Role.CUSTOMER)
        .annotate(
            order_count=Count("orders", distinct=True),
            total_spent=Coalesce(
                Sum(
                    "orders__total",
                    filter=Q(orders__status__in=REVENUE_ORDER_STATUSES),
                ),
                Value(0),
                output_field=DecimalField(max_digits=12, decimal_places=2),
            ),
        )
        .order_by("-date_joined")
    )
    return render(request, "dashboard/customers.html", {"customers": customers})


@admin_required
def dashboard_orders_view(request: HttpRequest) -> HttpResponse:
    """Manage all customer orders with optional status filter."""
    orders = Order.objects.select_related("user").order_by("-created_at")
    status_filter = request.GET.get("status", "").strip()
    valid_statuses = {choice[0] for choice in Order.Status.choices}
    if status_filter in valid_statuses:
        orders = orders.filter(status=status_filter)
    else:
        status_filter = ""

    return render(
        request,
        "dashboard/orders.html",
        {
            "orders": orders,
            "status_filter": status_filter,
            "status_choices": Order.Status.choices,
        },
    )


@admin_required
def dashboard_reviews_view(request: HttpRequest) -> HttpResponse:
    """List all customer reviews for moderation (approve/hide/delete)."""
    reviews = Review.objects.select_related("user", "product").order_by("-created_at")
    filter_key = request.GET.get("status", "").strip()
    if filter_key == "hidden":
        reviews = reviews.filter(is_approved=False)
    elif filter_key == "approved":
        reviews = reviews.filter(is_approved=True)
    else:
        filter_key = ""

    return render(
        request,
        "dashboard/reviews.html",
        {"reviews": reviews, "filter_key": filter_key},
    )


@admin_required
@require_POST
def dashboard_review_toggle_view(request: HttpRequest, pk: int) -> HttpResponse:
    """Toggle a review's visibility (is_approved) on the storefront."""
    review = get_object_or_404(Review, pk=pk)
    review.is_approved = not review.is_approved
    review.save(update_fields=["is_approved", "updated_at"])
    state = "approved" if review.is_approved else "hidden"
    messages.success(request, f"Review #{review.pk} marked as {state}.")
    return redirect("dashboard:reviews")

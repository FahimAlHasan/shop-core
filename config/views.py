"""Core site-wide views for the public storefront landing page and health check."""

from django.db.models import Count, Q
from django.http import HttpRequest, HttpResponse, JsonResponse
from django.shortcuts import render

from apps.catalog.models import Category, Product


def home_view(request: HttpRequest) -> HttpResponse:
    """Render the public e-commerce storefront landing page."""
    featured_categories = (
        Category.objects.filter(is_active=True)
        .annotate(
            active_product_count=Count(
                "products",
                filter=Q(products__is_active=True),
            )
        )
        .order_by("name")[:6]
    )
    new_arrivals = (
        Product.objects.filter(is_active=True, category__is_active=True)
        .select_related("category")
        .prefetch_related("images")
        .order_by("-created_at")[:8]
    )
    return render(
        request,
        "pages/home.html",
        {
            "featured_categories": featured_categories,
            "new_arrivals": new_arrivals,
        },
    )


def health_check_view(request: HttpRequest) -> JsonResponse:
    """Lightweight liveness endpoint used by Docker/monitoring checks."""
    return JsonResponse({"status": "ok"})

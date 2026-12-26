"""Public storefront and admin CRUD views for the catalog."""

from decimal import Decimal, InvalidOperation

from django.contrib import messages
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import ProtectedError, Q
from django.http import HttpRequest, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from apps.accounts.permissions import admin_required
from apps.catalog.forms import CategoryForm, ProductForm, ProductImageForm
from apps.catalog.models import Category, Product, ProductImage
from apps.reviews.forms import ReviewForm
from apps.reviews.models import Review, WishlistItem
from apps.reviews.services import get_product_rating_summary, has_verified_purchase

PRODUCTS_PER_PAGE = 12

# Whitelist allowed sort options so raw user input is never passed to order_by().
SORT_OPTIONS = {
    "newest": "-created_at",
    "price_asc": "price",
    "price_desc": "-price",
    "name_asc": "name",
}


def _parse_decimal(raw_value: str) -> Decimal | None:
    """Safely parse a query-string price filter without raising on bad input."""
    if not raw_value:
        return None
    try:
        value = Decimal(raw_value)
    except (InvalidOperation, ValueError):
        return None
    return value if value >= 0 else None


def product_list_view(request: HttpRequest) -> HttpResponse:
    """Browse active products with search, filtering, sorting, and pagination."""
    queryset = (
        Product.objects.filter(is_active=True, category__is_active=True)
        .select_related("category")
        .prefetch_related("images")
    )

    search_query = request.GET.get("q", "").strip()
    if search_query:
        queryset = queryset.filter(
            Q(name__icontains=search_query)
            | Q(description__icontains=search_query)
            | Q(sku__icontains=search_query)
        )

    category_slug = request.GET.get("category", "").strip()
    active_category = None
    if category_slug:
        active_category = Category.objects.filter(
            slug=category_slug, is_active=True
        ).first()
        if active_category:
            queryset = queryset.filter(
                Q(category=active_category) | Q(category__parent=active_category)
            )
        else:
            queryset = queryset.none()

    min_price = _parse_decimal(request.GET.get("min_price", "").strip())
    if min_price is not None:
        queryset = queryset.filter(price__gte=min_price)

    max_price = _parse_decimal(request.GET.get("max_price", "").strip())
    if max_price is not None:
        queryset = queryset.filter(price__lte=max_price)

    in_stock_only = request.GET.get("in_stock") == "1"
    if in_stock_only:
        queryset = queryset.filter(stock__gt=0)

    sort_key = request.GET.get("sort", "newest")
    if sort_key not in SORT_OPTIONS:
        sort_key = "newest"
    queryset = queryset.order_by(SORT_OPTIONS[sort_key])

    paginator = Paginator(queryset, PRODUCTS_PER_PAGE)
    page_obj = paginator.get_page(request.GET.get("page"))

    # Preserve active filters/search/sort on pagination links.
    query_params = request.GET.copy()
    query_params.pop("page", None)

    categories = Category.objects.filter(is_active=True).order_by("name")
    context = {
        "page_obj": page_obj,
        "categories": categories,
        "active_category": active_category,
        "search_query": search_query,
        "min_price": request.GET.get("min_price", "").strip(),
        "max_price": request.GET.get("max_price", "").strip(),
        "in_stock_only": in_stock_only,
        "sort_key": sort_key,
        "filter_querystring": query_params.urlencode(),
    }
    return render(request, "catalog/product_list.html", context)


def product_detail_view(request: HttpRequest, slug: str) -> HttpResponse:
    """Display product details, image gallery, availability, and related items."""
    product = get_object_or_404(
        Product.objects.select_related("category").prefetch_related("images"),
        slug=slug,
        is_active=True,
        category__is_active=True,
    )
    related_products = (
        Product.objects.filter(
            category=product.category,
            is_active=True,
        )
        .exclude(pk=product.pk)
        .select_related("category")
        .prefetch_related("images")[:4]
    )
    rating_summary = get_product_rating_summary(product)
    reviews = Review.objects.filter(product=product, is_approved=True).select_related(
        "user"
    )
    is_wishlisted = False
    has_reviewed = False
    can_review = False
    if request.user.is_authenticated:
        is_wishlisted = WishlistItem.objects.filter(
            user=request.user, product=product
        ).exists()
        has_reviewed = Review.objects.filter(
            user=request.user, product=product
        ).exists()
        can_review = not has_reviewed and has_verified_purchase(request.user, product)

    return render(
        request,
        "catalog/product_detail.html",
        {
            "product": product,
            "images": product.images.all(),
            "related_products": related_products,
            "rating_summary": rating_summary,
            "reviews": reviews,
            "is_wishlisted": is_wishlisted,
            "has_reviewed": has_reviewed,
            "can_review": can_review,
            "review_form": ReviewForm() if can_review else None,
        },
    )


@admin_required
def category_create_view(request: HttpRequest) -> HttpResponse:
    """Admin-only view to create a new category."""
    if request.method == "POST":
        form = CategoryForm(request.POST)
        if form.is_valid():
            form.save()
            messages.success(request, "Category created.")
            return redirect("catalog:product_list")
    else:
        form = CategoryForm()
    return render(
        request,
        "catalog/form.html",
        {"form": form, "page_title": "Add Category", "submit_label": "Create category"},
    )


@admin_required
def category_update_view(request: HttpRequest, pk: int) -> HttpResponse:
    """Admin-only view to update an existing category."""
    category = get_object_or_404(Category, pk=pk)
    if request.method == "POST":
        form = CategoryForm(request.POST, instance=category)
        if form.is_valid():
            form.save()
            messages.success(request, "Category updated.")
            return redirect("catalog:product_list")
    else:
        form = CategoryForm(instance=category)
    return render(
        request,
        "catalog/form.html",
        {
            "form": form,
            "page_title": f"Edit Category: {category.name}",
            "submit_label": "Save changes",
        },
    )


@admin_required
@require_POST
def category_delete_view(request: HttpRequest, pk: int) -> HttpResponse:
    """Admin-only POST view to delete a category (guards protected products)."""
    category = get_object_or_404(Category, pk=pk)
    try:
        category.delete()
        messages.success(request, "Category deleted.")
    except ProtectedError:
        messages.error(
            request,
            "Cannot delete this category because it still contains products.",
        )
    return redirect("catalog:product_list")


@admin_required
def product_create_view(request: HttpRequest) -> HttpResponse:
    """Admin-only view to create a new product."""
    if request.method == "POST":
        form = ProductForm(request.POST)
        if form.is_valid():
            product = form.save()
            messages.success(request, "Product created.")
            return redirect("catalog:product_detail", slug=product.slug)
    else:
        form = ProductForm()
    return render(
        request,
        "catalog/form.html",
        {"form": form, "page_title": "Add Product", "submit_label": "Create product"},
    )


@admin_required
def product_update_view(request: HttpRequest, pk: int) -> HttpResponse:
    """Admin-only view to edit a product."""
    product = get_object_or_404(Product, pk=pk)
    if request.method == "POST":
        form = ProductForm(request.POST, instance=product)
        if form.is_valid():
            product = form.save()
            messages.success(request, "Product updated.")
            return redirect("catalog:product_detail", slug=product.slug)
    else:
        form = ProductForm(instance=product)
    return render(
        request,
        "catalog/form.html",
        {
            "form": form,
            "page_title": f"Edit Product: {product.name}",
            "submit_label": "Save changes",
        },
    )


@admin_required
@require_POST
def product_delete_view(request: HttpRequest, pk: int) -> HttpResponse:
    """Admin-only POST view to delete a product."""
    product = get_object_or_404(Product, pk=pk)
    product.delete()
    messages.success(request, "Product deleted.")
    return redirect("catalog:product_list")


@admin_required
def product_image_upload_view(request: HttpRequest, pk: int) -> HttpResponse:
    """Admin-only view to upload a validated image for a product."""
    product = get_object_or_404(Product, pk=pk)
    if request.method == "POST":
        form = ProductImageForm(request.POST, request.FILES)
        if form.is_valid():
            with transaction.atomic():
                img = form.save(commit=False)
                img.product = product
                if img.is_primary:
                    ProductImage.objects.filter(
                        product=product, is_primary=True
                    ).update(is_primary=False)
                img.save()
            messages.success(request, "Product image uploaded.")
            return redirect("catalog:product_detail", slug=product.slug)
    else:
        form = ProductImageForm()
    return render(
        request,
        "catalog/form.html",
        {
            "form": form,
            "page_title": f"Upload Image for {product.name}",
            "submit_label": "Upload image",
            "is_multipart": True,
        },
    )


@admin_required
@require_POST
def product_image_delete_view(request: HttpRequest, pk: int) -> HttpResponse:
    """Admin-only POST view to remove a product image."""
    image = get_object_or_404(ProductImage, pk=pk)
    product_slug = image.product.slug
    image.delete()
    messages.success(request, "Product image removed.")
    return redirect("catalog:product_detail", slug=product_slug)

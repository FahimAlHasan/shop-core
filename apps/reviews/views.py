"""Views for customer wishlists and verified-buyer product reviews."""

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import IntegrityError
from django.http import Http404, HttpRequest, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from apps.catalog.models import Product
from apps.reviews.forms import ReviewForm
from apps.reviews.models import Review, WishlistItem
from apps.reviews.services import has_verified_purchase


@login_required
def wishlist_list_view(request: HttpRequest) -> HttpResponse:
    """Display the authenticated user's saved wishlist items."""
    items = (
        WishlistItem.objects.filter(user=request.user)
        .select_related("product", "product__category")
        .prefetch_related("product__images")
    )
    return render(request, "reviews/wishlist.html", {"items": items})


@login_required
@require_POST
def wishlist_toggle_view(request: HttpRequest, product_id: int) -> HttpResponse:
    """Add or remove an active product from the user's wishlist (POST only)."""
    product = get_object_or_404(
        Product.objects.select_related("category"),
        pk=product_id,
        is_active=True,
        category__is_active=True,
    )
    existing = WishlistItem.objects.filter(user=request.user, product=product).first()
    if existing:
        existing.delete()
        messages.info(request, f'Removed "{product.name}" from your wishlist.')
    else:
        WishlistItem.objects.create(user=request.user, product=product)
        messages.success(request, f'Saved "{product.name}" to your wishlist.')

    next_url = request.POST.get("next")
    if next_url == "wishlist":
        return redirect("reviews:wishlist")
    return redirect("catalog:product_detail", slug=product.slug)


@login_required
@require_POST
def review_create_view(request: HttpRequest, product_id: int) -> HttpResponse:
    """Create a review only if the user is a verified buyer and hasn't reviewed yet."""
    product = get_object_or_404(
        Product.objects.select_related("category"),
        pk=product_id,
        is_active=True,
        category__is_active=True,
    )

    if not has_verified_purchase(request.user, product):
        messages.error(request, "Only verified buyers can review this product.")
        return redirect("catalog:product_detail", slug=product.slug)

    if Review.objects.filter(user=request.user, product=product).exists():
        messages.error(request, "You have already submitted a review for this product.")
        return redirect("catalog:product_detail", slug=product.slug)

    form = ReviewForm(request.POST)
    if not form.is_valid():
        messages.error(request, "Please submit a valid rating between 1 and 5.")
        return redirect("catalog:product_detail", slug=product.slug)

    try:
        review = form.save(commit=False)
        review.user = request.user
        review.product = product
        review.save()
    except IntegrityError:
        messages.error(request, "You have already submitted a review for this product.")
        return redirect("catalog:product_detail", slug=product.slug)

    messages.success(request, "Thank you! Your review has been posted.")
    return redirect("catalog:product_detail", slug=product.slug)


@login_required
@require_POST
def review_delete_view(request: HttpRequest, pk: int) -> HttpResponse:
    """Delete a review if owned by the current user or an administrator."""
    review = get_object_or_404(Review.objects.select_related("product"), pk=pk)
    if review.user_id != request.user.pk and not request.user.is_admin_role:
        raise Http404("Review not found.")

    product_slug = review.product.slug
    review.delete()
    messages.success(request, "Review deleted.")
    return redirect("catalog:product_detail", slug=product_slug)

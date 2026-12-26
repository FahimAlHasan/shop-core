"""URL routes for wishlist and product review actions."""

from django.urls import path

from apps.reviews import views

app_name = "reviews"

urlpatterns = [
    path("wishlist/", views.wishlist_list_view, name="wishlist"),
    path(
        "wishlist/toggle/<int:product_id>/",
        views.wishlist_toggle_view,
        name="wishlist_toggle",
    ),
    path(
        "products/<int:product_id>/review/",
        views.review_create_view,
        name="review_create",
    ),
    path("<int:pk>/delete/", views.review_delete_view, name="review_delete"),
]

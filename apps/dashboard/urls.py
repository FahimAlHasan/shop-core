"""URL routes for the store administration dashboard."""

from django.urls import path

from apps.dashboard import views

app_name = "dashboard"

urlpatterns = [
    path("", views.dashboard_index_view, name="index"),
    path("products/", views.dashboard_products_view, name="products"),
    path(
        "products/<int:pk>/stock/",
        views.dashboard_product_stock_update_view,
        name="product_stock_update",
    ),
    path("categories/", views.dashboard_categories_view, name="categories"),
    path("customers/", views.dashboard_customers_view, name="customers"),
    path("orders/", views.dashboard_orders_view, name="orders"),
    path("reviews/", views.dashboard_reviews_view, name="reviews"),
    path(
        "reviews/<int:pk>/toggle/",
        views.dashboard_review_toggle_view,
        name="review_toggle",
    ),
]

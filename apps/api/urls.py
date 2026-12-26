"""URL routes for the versioned REST API (/api/v1/)."""

from django.urls import path

from apps.api import views

app_name = "api"

urlpatterns = [
    path("auth/token/", views.ThrottledObtainAuthToken.as_view(), name="token"),
    path("categories/", views.CategoryListCreateAPIView.as_view(), name="categories"),
    path("products/", views.ProductListCreateAPIView.as_view(), name="products"),
    path(
        "products/<slug:slug>/",
        views.ProductDetailAPIView.as_view(),
        name="product_detail",
    ),
    path("cart/", views.CartDetailAPIView.as_view(), name="cart"),
    path("cart/items/", views.CartItemAddAPIView.as_view(), name="cart_add"),
    path("orders/", views.OrderListAPIView.as_view(), name="orders"),
    path(
        "orders/<str:order_number>/",
        views.OrderDetailAPIView.as_view(),
        name="order_detail",
    ),
]

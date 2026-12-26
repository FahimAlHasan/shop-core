"""URL routes for checkout and order management."""

from django.urls import path

from apps.orders import views

app_name = "orders"

urlpatterns = [
    path("checkout/", views.checkout_view, name="checkout"),
    path("", views.order_list_view, name="list"),
    path("<str:order_number>/", views.order_detail_view, name="detail"),
    path("<str:order_number>/cancel/", views.order_cancel_view, name="cancel"),
    path(
        "<str:order_number>/status/",
        views.order_update_status_view,
        name="update_status",
    ),
]

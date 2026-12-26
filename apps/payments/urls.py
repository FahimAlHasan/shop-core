"""URL routes for COD, SSLCommerz sandbox, callbacks, and refunds."""

from django.urls import path

from apps.payments import views

app_name = "payments"

urlpatterns = [
    path(
        "order/<str:order_number>/",
        views.payment_select_view,
        name="select",
    ),
    path(
        "order/<str:order_number>/cod/",
        views.payment_cod_view,
        name="cod",
    ),
    path(
        "order/<str:order_number>/sslcommerz/",
        views.payment_sslcommerz_start_view,
        name="sslcommerz_start",
    ),
    path(
        "sslcommerz/success/",
        views.sslcommerz_success_view,
        name="sslcommerz_success",
    ),
    path(
        "sslcommerz/fail/",
        views.sslcommerz_fail_view,
        name="sslcommerz_fail",
    ),
    path(
        "sslcommerz/cancel/",
        views.sslcommerz_cancel_view,
        name="sslcommerz_cancel",
    ),
    path(
        "sslcommerz/ipn/",
        views.sslcommerz_ipn_view,
        name="sslcommerz_ipn",
    ),
    path("<int:pk>/refund/", views.payment_refund_view, name="refund"),
]

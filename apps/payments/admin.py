"""Django admin registration for payment records."""

from django.contrib import admin

from apps.payments.models import Payment


@admin.register(Payment)
class PaymentAdmin(admin.ModelAdmin):
    list_display = (
        "transaction_id",
        "order",
        "method",
        "status",
        "amount",
        "currency",
        "created_at",
    )
    list_filter = ("method", "status", "currency")
    search_fields = ("transaction_id", "order__order_number", "gateway_val_id")
    readonly_fields = (
        "transaction_id",
        "gateway_session_key",
        "gateway_val_id",
        "bank_tran_id",
        "refund_ref_id",
        "refunded_at",
    )

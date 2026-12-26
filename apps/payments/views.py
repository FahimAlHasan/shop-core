"""Views for COD selection, SSLCommerz checkout, verified callbacks, and refunds."""

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import Http404, HttpRequest, HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST

from apps.accounts.permissions import admin_required
from apps.orders.models import Order
from apps.payments.models import Payment
from apps.payments.services import (
    PaymentError,
    create_cod_payment,
    initiate_sslcommerz_payment,
    mark_payment_outcome,
    refund_payment,
    verify_sslcommerz_callback,
)


def _get_owned_order_or_404(request: HttpRequest, order_number: str) -> Order:
    order = get_object_or_404(
        Order.objects.select_related("user"), order_number=order_number
    )
    if order.user_id != request.user.pk and not request.user.is_admin_role:
        raise Http404("Order not found.")
    return order


@login_required
def payment_select_view(request: HttpRequest, order_number: str) -> HttpResponse:
    """Allow the order owner to choose Cash on Delivery or SSLCommerz online payment."""
    order = _get_owned_order_or_404(request, order_number)
    if order.status != Order.Status.PENDING:
        messages.info(request, "This order is no longer awaiting payment.")
        return redirect("orders:detail", order_number=order.order_number)

    return render(
        request,
        "payments/select_method.html",
        {"order": order, "payments": order.payments.all()},
    )


@login_required
@require_POST
def payment_cod_view(request: HttpRequest, order_number: str) -> HttpResponse:
    """Record a Cash on Delivery payment attempt for the customer's order."""
    order = _get_owned_order_or_404(request, order_number)
    try:
        create_cod_payment(order)
        messages.success(
            request,
            f"Cash on Delivery selected for order {order.order_number}. Pay on delivery!",
        )
    except PaymentError as exc:
        messages.error(request, str(exc))
    return redirect("orders:detail", order_number=order.order_number)


@login_required
@require_POST
def payment_sslcommerz_start_view(
    request: HttpRequest, order_number: str
) -> HttpResponse:
    """Initiate an SSLCommerz v4 sandbox payment session and redirect the buyer."""
    order = _get_owned_order_or_404(request, order_number)
    try:
        _, gateway_url = initiate_sslcommerz_payment(
            order=order,
            success_url=request.build_absolute_uri(
                reverse("payments:sslcommerz_success")
            ),
            fail_url=request.build_absolute_uri(reverse("payments:sslcommerz_fail")),
            cancel_url=request.build_absolute_uri(
                reverse("payments:sslcommerz_cancel")
            ),
            ipn_url=request.build_absolute_uri(reverse("payments:sslcommerz_ipn")),
        )
    except PaymentError as exc:
        messages.error(request, str(exc))
        return redirect("payments:select", order_number=order.order_number)

    return redirect(gateway_url)


@csrf_exempt
def sslcommerz_success_view(request: HttpRequest) -> HttpResponse:
    """Handle SSLCommerz browser redirect using server-to-server validation."""
    params = request.POST if request.method == "POST" else request.GET
    tran_id = params.get("tran_id", "").strip()
    val_id = params.get("val_id", "").strip()

    try:
        payment, already_processed = verify_sslcommerz_callback(tran_id, val_id)
    except PaymentError as exc:
        messages.error(request, f"Payment verification failed: {exc}")
        return redirect("orders:list")

    if already_processed:
        messages.info(request, "This payment was already verified.")
    else:
        messages.success(
            request,
            f"Payment verified! Order {payment.order.order_number} is now Paid.",
        )
    return redirect("orders:detail", order_number=payment.order.order_number)


@csrf_exempt
def sslcommerz_fail_view(request: HttpRequest) -> HttpResponse:
    """Handle failed SSLCommerz redirect without marking the order paid."""
    params = request.POST if request.method == "POST" else request.GET
    tran_id = params.get("tran_id", "").strip()
    payment = mark_payment_outcome(tran_id, Payment.Status.FAILED)
    messages.error(request, "Your online payment failed. You can try again below.")
    if payment:
        return redirect("payments:select", order_number=payment.order.order_number)
    return redirect("orders:list")


@csrf_exempt
def sslcommerz_cancel_view(request: HttpRequest) -> HttpResponse:
    """Handle cancelled SSLCommerz redirect."""
    params = request.POST if request.method == "POST" else request.GET
    tran_id = params.get("tran_id", "").strip()
    payment = mark_payment_outcome(tran_id, Payment.Status.CANCELLED)
    messages.warning(request, "Payment was cancelled. You can choose another method.")
    if payment:
        return redirect("payments:select", order_number=payment.order.order_number)
    return redirect("orders:list")


@csrf_exempt
@require_POST
def sslcommerz_ipn_view(request: HttpRequest) -> JsonResponse:
    """Server-to-server Instant Payment Notification (IPN) endpoint."""
    tran_id = request.POST.get("tran_id", "").strip()
    val_id = request.POST.get("val_id", "").strip()
    status = request.POST.get("status", "").strip()

    if status == "FAILED":
        mark_payment_outcome(tran_id, Payment.Status.FAILED)
        return JsonResponse({"status": "recorded_failed"})
    if status == "CANCELLED":
        mark_payment_outcome(tran_id, Payment.Status.CANCELLED)
        return JsonResponse({"status": "recorded_cancelled"})

    try:
        payment, already_processed = verify_sslcommerz_callback(tran_id, val_id)
    except PaymentError as exc:
        return JsonResponse({"error": str(exc)}, status=400)

    return JsonResponse(
        {
            "status": "already_processed" if already_processed else "verified",
            "transaction_id": payment.transaction_id,
        }
    )


@admin_required
@require_POST
def payment_refund_view(request: HttpRequest, pk: int) -> HttpResponse:
    """Admin-only POST view to record a refund for a paid payment."""
    payment = get_object_or_404(Payment.objects.select_related("order"), pk=pk)
    reason = request.POST.get("reason", "")
    try:
        refund_payment(payment, actor=request.user, reason=reason)
        messages.success(
            request,
            f"Payment {payment.transaction_id} has been marked as refunded.",
        )
    except PaymentError as exc:
        messages.error(request, str(exc))
    return redirect("orders:detail", order_number=payment.order.order_number)

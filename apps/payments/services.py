"""Payment services for COD, SSLCommerz v4 initiation, server-side verification, and refunds."""

import json
import uuid
from decimal import Decimal, InvalidOperation
from urllib.error import URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from apps.orders.models import Order
from apps.orders.services import transition_order_status
from apps.payments.models import Payment


class PaymentError(Exception):
    """Raised when payment initiation, verification, or refund fails."""


def _post_form(url: str, payload: dict[str, str], timeout: int = 15) -> dict:
    """Send an application/x-www-form-urlencoded POST request using stdlib."""
    data = urlencode(payload).encode("utf-8")
    req = Request(
        url,
        data=data,
        headers={"Content-Type": "application/x-www-form-urlencoded"},
        method="POST",
    )
    try:
        with urlopen(req, timeout=timeout) as resp:  # noqa: S310
            return json.loads(resp.read().decode("utf-8"))
    except (URLError, json.JSONDecodeError, OSError) as exc:
        raise PaymentError("Unable to reach the payment gateway right now.") from exc


def _get_json(url: str, params: dict[str, str], timeout: int = 15) -> dict:
    """Send a GET request and parse JSON response using stdlib."""
    full_url = f"{url}?{urlencode(params)}"
    try:
        with urlopen(full_url, timeout=timeout) as resp:  # noqa: S310
            return json.loads(resp.read().decode("utf-8"))
    except (URLError, json.JSONDecodeError, OSError) as exc:
        raise PaymentError("Unable to verify payment with the gateway.") from exc


def _get_sslcommerz_config() -> tuple[str, str, str]:
    store_id = getattr(settings, "SSLCOMMERZ_STORE_ID", "").strip()
    store_passwd = getattr(settings, "SSLCOMMERZ_STORE_PASSWD", "").strip()
    base_url = getattr(
        settings, "SSLCOMMERZ_BASE_URL", "https://sandbox.sslcommerz.com"
    ).rstrip("/")
    if not store_id or not store_passwd:
        raise PaymentError(
            "SSLCommerz credentials are not configured in environment variables."
        )
    return store_id, store_passwd, base_url


@transaction.atomic
def create_cod_payment(order: Order) -> Payment:
    """Create a pending Cash on Delivery payment record idempotently."""
    locked_order = Order.objects.select_for_update().get(pk=order.pk)
    if locked_order.status != Order.Status.PENDING:
        raise PaymentError("Only pending orders can select Cash on Delivery.")

    existing = Payment.objects.filter(
        order=locked_order,
        method=Payment.Method.COD,
        status__in={Payment.Status.PENDING, Payment.Status.PAID},
    ).first()
    if existing:
        return existing

    return Payment.objects.create(
        order=locked_order,
        method=Payment.Method.COD,
        status=Payment.Status.PENDING,
        amount=locked_order.total,
        currency=getattr(settings, "DEFAULT_CURRENCY", "BDT"),
    )


def initiate_sslcommerz_payment(
    order: Order,
    success_url: str,
    fail_url: str,
    cancel_url: str,
    ipn_url: str,
) -> tuple[Payment, str]:
    """Create a payment attempt and open an SSLCommerz v4 checkout session."""
    if order.status != Order.Status.PENDING:
        raise PaymentError("Only pending orders can be paid online.")

    store_id, store_passwd, base_url = _get_sslcommerz_config()
    currency = getattr(settings, "DEFAULT_CURRENCY", "BDT")

    payment = Payment.objects.create(
        order=order,
        method=Payment.Method.SSLCOMMERZ,
        status=Payment.Status.PENDING,
        amount=order.total,
        currency=currency,
    )

    payload = {
        "store_id": store_id,
        "store_passwd": store_passwd,
        "total_amount": f"{payment.amount:.2f}",
        "currency": payment.currency,
        "tran_id": payment.transaction_id,
        "success_url": success_url,
        "fail_url": fail_url,
        "cancel_url": cancel_url,
        "ipn_url": ipn_url,
        "cus_name": order.shipping_full_name,
        "cus_email": order.user.email,
        "cus_phone": order.shipping_phone,
        "cus_add1": order.shipping_street_address,
        "cus_city": order.shipping_city,
        "cus_country": order.shipping_country,
        "shipping_method": "Courier",
        "product_name": f"ShopCore Order {order.order_number}",
        "product_category": "General",
        "product_profile": "physical-goods",
    }

    init_url = f"{base_url}/gwprocess/v4/api.php"
    response_data = _post_form(init_url, payload)
    gateway_url = response_data.get("GatewayPageURL", "")
    if response_data.get("status") != "SUCCESS" or not gateway_url:
        payment.status = Payment.Status.FAILED
        payment.save(update_fields=["status", "updated_at"])
        raise PaymentError(
            response_data.get("failedreason")
            or "Failed to initialize SSLCommerz payment session."
        )

    payment.gateway_session_key = response_data.get("sessionkey", "")
    payment.save(update_fields=["gateway_session_key", "updated_at"])
    return payment, gateway_url


@transaction.atomic
def verify_sslcommerz_callback(tran_id: str, val_id: str) -> tuple[Payment, bool]:
    """Verify an SSLCommerz callback server-to-server before marking order PAID.

    Returns (payment, already_processed). Idempotent so duplicate IPN or browser
    callbacks never double-process a payment or order.
    """
    if not tran_id or not val_id:
        raise PaymentError("Missing transaction ID or validation ID.")

    payment = (
        Payment.objects.select_for_update()
        .select_related("order")
        .filter(transaction_id=tran_id, method=Payment.Method.SSLCOMMERZ)
        .first()
    )
    if not payment:
        raise PaymentError("Payment record not found.")

    # Idempotency guard: duplicate callback for an already-paid transaction.
    if payment.status == Payment.Status.PAID:
        return payment, True

    if payment.status != Payment.Status.PENDING:
        raise PaymentError("This payment attempt can no longer be verified.")

    store_id, store_passwd, base_url = _get_sslcommerz_config()
    validate_url = f"{base_url}/validator/api/validationserverAPI.php"
    data = _get_json(
        validate_url,
        {
            "val_id": val_id,
            "store_id": store_id,
            "store_passwd": store_passwd,
            "v": "1",
            "format": "json",
        },
    )

    if data.get("status") not in {"VALID", "VALIDATED"}:
        payment.status = Payment.Status.FAILED
        payment.save(update_fields=["status", "updated_at"])
        raise PaymentError("Payment validation was rejected by the gateway.")

    if data.get("tran_id") != payment.transaction_id:
        raise PaymentError("Transaction ID mismatch during verification.")

    if data.get("currency") != payment.currency:
        raise PaymentError("Currency mismatch during verification.")

    try:
        verified_amount = Decimal(str(data.get("amount", "")))
    except InvalidOperation as exc:
        raise PaymentError("Invalid amount returned by gateway.") from exc

    if verified_amount != payment.amount:
        raise PaymentError("Payment amount mismatch during verification.")

    payment.status = Payment.Status.PAID
    payment.gateway_val_id = str(data.get("val_id", val_id))
    payment.bank_tran_id = str(data.get("bank_tran_id", ""))
    payment.save(
        update_fields=["status", "gateway_val_id", "bank_tran_id", "updated_at"]
    )

    if payment.order.status == Order.Status.PENDING:
        transition_order_status(
            payment.order,
            Order.Status.PAID,
            actor=payment.order.user,
        )

    return payment, False


@transaction.atomic
def mark_payment_outcome(tran_id: str, target_status: str) -> Payment | None:
    """Record a failed or cancelled callback only if the payment is still pending."""
    if target_status not in {Payment.Status.FAILED, Payment.Status.CANCELLED}:
        return None
    payment = (
        Payment.objects.select_for_update()
        .filter(transaction_id=tran_id, status=Payment.Status.PENDING)
        .first()
    )
    if not payment:
        return None
    payment.status = target_status
    payment.save(update_fields=["status", "updated_at"])
    return payment


@transaction.atomic
def refund_payment(payment: Payment, actor, reason: str = "") -> Payment:
    """Record a refund for a paid payment (admin workflow)."""
    locked = (
        Payment.objects.select_for_update().select_related("order").get(pk=payment.pk)
    )
    if not locked.can_be_refunded:
        raise PaymentError("Only paid payments can be refunded.")

    locked.status = Payment.Status.REFUNDED
    locked.refund_ref_id = f"REF-{uuid.uuid4().hex[:12].upper()}"
    locked.refund_reason = reason.strip()[:255]
    locked.refunded_at = timezone.now()
    locked.save(
        update_fields=[
            "status",
            "refund_ref_id",
            "refund_reason",
            "refunded_at",
            "updated_at",
        ]
    )
    return locked

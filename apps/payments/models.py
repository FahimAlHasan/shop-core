"""Database models for payment attempts, verification metadata, and refunds.

Security: We NEVER store card numbers, CVVs, PINs, or gateway credentials.
Only non-sensitive transaction references and statuses are persisted.
"""

import uuid

from django.db import models
from django.db.models import Q

from apps.orders.models import Order


def generate_transaction_id() -> str:
    """Generate a unique transaction identifier per payment attempt."""
    return f"TXN-{uuid.uuid4().hex[:16].upper()}"


class Payment(models.Model):
    """Single payment attempt associated with an order."""

    class Method(models.TextChoices):
        COD = "cod", "Cash on Delivery"
        SSLCOMMERZ = "sslcommerz", "SSLCommerz (Online)"

    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        PAID = "paid", "Paid"
        FAILED = "failed", "Failed"
        CANCELLED = "cancelled", "Cancelled"
        REFUNDED = "refunded", "Refunded"

    order = models.ForeignKey(
        Order,
        on_delete=models.PROTECT,
        related_name="payments",
    )
    method = models.CharField(max_length=20, choices=Method.choices)
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.PENDING,
        db_index=True,
    )
    transaction_id = models.CharField(
        max_length=40,
        unique=True,
        editable=False,
        default=generate_transaction_id,
        db_index=True,
    )
    amount = models.DecimalField(max_digits=10, decimal_places=2)
    currency = models.CharField(max_length=10, default="BDT")

    # Non-sensitive gateway references for verification and refund audits
    gateway_session_key = models.CharField(max_length=120, blank=True)
    gateway_val_id = models.CharField(max_length=120, blank=True)
    bank_tran_id = models.CharField(max_length=120, blank=True)

    # Refund workflow metadata
    refund_ref_id = models.CharField(max_length=120, blank=True)
    refund_reason = models.CharField(max_length=255, blank=True)
    refunded_at = models.DateTimeField(null=True, blank=True)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.CheckConstraint(
                condition=Q(amount__gte=0),
                name="payment_amount_gte_0",
            )
        ]

    @property
    def can_be_refunded(self) -> bool:
        return self.status == self.Status.PAID

    def __str__(self) -> str:
        return f"{self.transaction_id} — {self.get_method_display()} ({self.get_status_display()})"

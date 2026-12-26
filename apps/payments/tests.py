"""Tests for COD, SSLCommerz v4 verification, duplicate callbacks, IDOR, and refunds."""

from decimal import Decimal
from unittest.mock import patch

from django.test import TestCase, override_settings
from django.urls import reverse

from apps.accounts.models import User
from apps.orders.models import Order
from apps.payments.models import Payment


@override_settings(
    SSLCOMMERZ_STORE_ID="test_store",
    SSLCOMMERZ_STORE_PASSWD="test_passwd",
    SSLCOMMERZ_BASE_URL="https://sandbox.sslcommerz.com",
    DEFAULT_CURRENCY="BDT",
)
class PaymentsFlowAndSecurityTests(TestCase):
    """Verify payment lifecycle, server-to-server verification, and security rules."""

    def setUp(self) -> None:
        self.customer = User.objects.create_user(
            username="buyer",
            email="buyer@example.com",
            password="StrongPass!234",
            role=User.Role.CUSTOMER,
        )
        self.other_customer = User.objects.create_user(
            username="other",
            email="other@example.com",
            password="StrongPass!234",
            role=User.Role.CUSTOMER,
        )
        self.admin = User.objects.create_user(
            username="adminuser",
            email="admin@example.com",
            password="StrongPass!234",
            role=User.Role.ADMIN,
        )
        self.order = Order.objects.create(
            user=self.customer,
            status=Order.Status.PENDING,
            shipping_full_name="Buyer One",
            shipping_phone="01700000001",
            shipping_street_address="12 Lake Road",
            shipping_city="Dhaka",
            shipping_postal_code="1205",
            shipping_country="Bangladesh",
            subtotal=Decimal("100.00"),
            shipping_cost=Decimal("5.00"),
            total=Decimal("105.00"),
        )

    def test_cod_payment_is_idempotent_and_blocks_idor(self) -> None:
        # Other customer gets 404
        self.client.force_login(self.other_customer)
        self.assertEqual(
            self.client.get(
                reverse("payments:select", args=[self.order.order_number])
            ).status_code,
            404,
        )
        self.assertEqual(
            self.client.post(
                reverse("payments:cod", args=[self.order.order_number])
            ).status_code,
            404,
        )

        # Owner selects COD twice -> only one COD record created
        self.client.force_login(self.customer)
        self.client.post(reverse("payments:cod", args=[self.order.order_number]))
        self.client.post(reverse("payments:cod", args=[self.order.order_number]))
        self.assertEqual(Payment.objects.filter(order=self.order).count(), 1)
        payment = Payment.objects.get(order=self.order)
        self.assertEqual(payment.method, Payment.Method.COD)
        self.assertEqual(payment.status, Payment.Status.PENDING)
        self.assertEqual(payment.amount, Decimal("105.00"))

    @patch("apps.payments.services._post_form")
    def test_sslcommerz_initiation_saves_session_and_redirects(
        self, mock_post_form
    ) -> None:
        mock_post_form.return_value = {
            "status": "SUCCESS",
            "sessionkey": "SESSION123",
            "GatewayPageURL": "https://sandbox.sslcommerz.com/gwprocess/v4/gw.php?Q=pay&SESSIONKEY=SESSION123",
        }
        self.client.force_login(self.customer)
        resp = self.client.post(
            reverse("payments:sslcommerz_start", args=[self.order.order_number])
        )
        self.assertEqual(resp.status_code, 302)
        self.assertIn("SESSIONKEY=SESSION123", resp["Location"])
        payment = Payment.objects.get(order=self.order)
        self.assertEqual(payment.gateway_session_key, "SESSION123")

    @patch("apps.payments.services._get_json")
    def test_verified_callback_and_duplicate_ipn_idempotency(
        self, mock_get_json
    ) -> None:
        payment = Payment.objects.create(
            order=self.order,
            method=Payment.Method.SSLCOMMERZ,
            status=Payment.Status.PENDING,
            amount=Decimal("105.00"),
            currency="BDT",
        )
        mock_get_json.return_value = {
            "status": "VALID",
            "tran_id": payment.transaction_id,
            "val_id": "VAL999",
            "amount": "105.00",
            "currency": "BDT",
            "bank_tran_id": "BANK123",
        }

        first = self.client.post(
            reverse("payments:sslcommerz_ipn"),
            {"tran_id": payment.transaction_id, "val_id": "VAL999"},
        )
        self.assertEqual(first.status_code, 200)
        self.assertEqual(first.json()["status"], "verified")

        payment.refresh_from_db()
        self.order.refresh_from_db()
        self.assertEqual(payment.status, Payment.Status.PAID)
        self.assertEqual(payment.gateway_val_id, "VAL999")
        self.assertEqual(self.order.status, Order.Status.PAID)

        # Duplicate callback must be idempotent and NOT call gateway again
        mock_get_json.reset_mock()
        dup = self.client.post(
            reverse("payments:sslcommerz_ipn"),
            {"tran_id": payment.transaction_id, "val_id": "VAL999"},
        )
        self.assertEqual(dup.status_code, 200)
        self.assertEqual(dup.json()["status"], "already_processed")
        mock_get_json.assert_not_called()

    @patch("apps.payments.services._get_json")
    def test_tampered_amount_in_validation_is_rejected(self, mock_get_json) -> None:
        payment = Payment.objects.create(
            order=self.order,
            method=Payment.Method.SSLCOMMERZ,
            status=Payment.Status.PENDING,
            amount=Decimal("105.00"),
            currency="BDT",
        )
        mock_get_json.return_value = {
            "status": "VALID",
            "tran_id": payment.transaction_id,
            "val_id": "VALBAD",
            "amount": "1.00",  # Mismatched amount!
            "currency": "BDT",
        }
        resp = self.client.post(
            reverse("payments:sslcommerz_ipn"),
            {"tran_id": payment.transaction_id, "val_id": "VALBAD"},
        )
        self.assertEqual(resp.status_code, 400)
        self.order.refresh_from_db()
        payment.refresh_from_db()
        self.assertEqual(self.order.status, Order.Status.PENDING)
        self.assertEqual(payment.status, Payment.Status.PENDING)

    def test_fail_and_cancel_callbacks_do_not_mark_order_paid(self) -> None:
        payment = Payment.objects.create(
            order=self.order,
            method=Payment.Method.SSLCOMMERZ,
            status=Payment.Status.PENDING,
            amount=Decimal("105.00"),
            currency="BDT",
        )
        self.client.post(
            reverse("payments:sslcommerz_fail"),
            {"tran_id": payment.transaction_id},
        )
        payment.refresh_from_db()
        self.order.refresh_from_db()
        self.assertEqual(payment.status, Payment.Status.FAILED)
        self.assertEqual(self.order.status, Order.Status.PENDING)

    def test_refund_requires_admin_and_blocks_double_refund(self) -> None:
        payment = Payment.objects.create(
            order=self.order,
            method=Payment.Method.SSLCOMMERZ,
            status=Payment.Status.PAID,
            amount=Decimal("105.00"),
            currency="BDT",
        )
        refund_url = reverse("payments:refund", args=[payment.pk])

        # Customer forbidden
        self.client.force_login(self.customer)
        self.assertEqual(self.client.post(refund_url).status_code, 403)

        # Admin refunds once
        self.client.force_login(self.admin)
        self.client.post(refund_url, {"reason": "Customer requested cancellation"})
        payment.refresh_from_db()
        self.assertEqual(payment.status, Payment.Status.REFUNDED)
        self.assertTrue(payment.refund_ref_id.startswith("REF-"))
        self.assertIsNotNone(payment.refunded_at)
        first_ref = payment.refund_ref_id

        # Second refund does not overwrite original refund record
        self.client.post(refund_url, {"reason": "Duplicate attempt"})
        payment.refresh_from_db()
        self.assertEqual(payment.refund_ref_id, first_ref)

"""Tests for order emails, low-stock alerts, contact form, and support inbox."""

from decimal import Decimal

from django.core import mail
from django.test import TestCase
from django.urls import reverse

from apps.accounts.models import Address, User
from apps.cart.models import Cart, CartItem
from apps.catalog.models import Category, Product
from apps.notifications.models import ContactMessage
from apps.orders.models import Order
from apps.orders.services import create_order_from_cart, transition_order_status


class NotificationsTests(TestCase):
    """Verify transactional emails, low-stock alerts, and support workflows."""

    def setUp(self) -> None:
        self.customer = User.objects.create_user(
            username="alice",
            email="alice@example.com",
            password="StrongPass!234",
            role=User.Role.CUSTOMER,
        )
        self.admin = User.objects.create_user(
            username="storeadmin",
            email="admin@example.com",
            password="StrongPass!234",
            role=User.Role.ADMIN,
        )
        self.address = Address.objects.create(
            user=self.customer,
            full_name="Alice Rahman",
            phone="01700000001",
            street_address="12 Lake Road",
            city="Dhaka",
            postal_code="1205",
            country="Bangladesh",
            is_default=True,
        )
        self.category = Category.objects.create(name="Gadgets", slug="gadgets")
        self.product = Product.objects.create(
            category=self.category,
            name="Wireless Mouse",
            slug="wireless-mouse",
            sku="GAD-101",
            price=Decimal("25.00"),
            stock=6,
        )

    def test_order_creation_sends_confirmation_and_low_stock_alert_on_commit(
        self,
    ) -> None:
        cart = Cart.objects.create(user=self.customer)
        # Buying 2 drops stock from 6 -> 4 (<= LOW_STOCK_THRESHOLD of 5)
        CartItem.objects.create(cart=cart, product=self.product, quantity=2)

        with self.captureOnCommitCallbacks(execute=True):
            order = create_order_from_cart(self.customer, self.address)

        self.assertEqual(len(mail.outbox), 2)
        subjects = [m.subject for m in mail.outbox]
        self.assertTrue(
            any(f"Order Confirmed — {order.order_number}" in s for s in subjects)
        )
        self.assertTrue(any("Low Stock Alert: Wireless Mouse" in s for s in subjects))

    def test_order_status_change_sends_status_email_on_commit(self) -> None:
        cart = Cart.objects.create(user=self.customer)
        CartItem.objects.create(cart=cart, product=self.product, quantity=1)
        with self.captureOnCommitCallbacks(execute=True):
            order = create_order_from_cart(self.customer, self.address)

        mail.outbox.clear()
        with self.captureOnCommitCallbacks(execute=True):
            transition_order_status(order, Order.Status.PAID, actor=self.admin)

        self.assertEqual(len(mail.outbox), 1)
        self.assertIn("Order Update (Paid)", mail.outbox[0].subject)
        self.assertEqual(mail.outbox[0].to, ["alice@example.com"])

    def test_contact_form_saves_message_and_notifies_admin(self) -> None:
        resp = self.client.post(
            reverse("notifications:contact"),
            {
                "name": "Guest User",
                "email": "guest@example.com",
                "subject": "Shipping question",
                "message": "Do you deliver outside Dhaka?",
                # Tampered flag must be ignored
                "is_resolved": "on",
            },
        )
        self.assertRedirects(resp, reverse("notifications:contact"))
        inquiry = ContactMessage.objects.get(email="guest@example.com")
        self.assertFalse(inquiry.is_resolved)
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn("New Support Inquiry: Shipping question", mail.outbox[0].subject)
        self.assertEqual(mail.outbox[0].to, ["admin@example.com"])

    def test_support_inbox_rbac_and_resolve_toggle(self) -> None:
        inquiry = ContactMessage.objects.create(
            name="Guest",
            email="guest@example.com",
            subject="Help",
            message="Need assistance",
        )
        inbox_url = reverse("notifications:inbox")
        toggle_url = reverse("notifications:inbox_toggle", args=[inquiry.pk])

        # Customer blocked
        self.client.force_login(self.customer)
        self.assertEqual(self.client.get(inbox_url).status_code, 403)
        self.assertEqual(self.client.post(toggle_url).status_code, 403)

        # Admin can view and toggle (POST only)
        self.client.force_login(self.admin)
        self.assertEqual(self.client.get(toggle_url).status_code, 405)
        self.client.post(toggle_url)
        inquiry.refresh_from_db()
        self.assertTrue(inquiry.is_resolved)

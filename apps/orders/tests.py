"""Tests for atomic checkout, inventory updates, snapshots, IDOR, and status rules."""

from decimal import Decimal

from django.test import TestCase
from django.urls import reverse

from apps.accounts.models import Address, User
from apps.cart.models import Cart, CartItem
from apps.catalog.models import Category, Product
from apps.orders.models import Order
from apps.orders.services import SHIPPING_FLAT_RATE, OrderError, transition_order_status


class OrderCheckoutAndSecurityTests(TestCase):
    """Verify checkout atomicity, snapshots, inventory, IDOR, and lifecycle rules."""

    def setUp(self) -> None:
        self.customer = User.objects.create_user(
            username="alice",
            email="alice@example.com",
            password="StrongPass!234",
            role=User.Role.CUSTOMER,
        )
        self.other_customer = User.objects.create_user(
            username="bob",
            email="bob@example.com",
            password="StrongPass!234",
            role=User.Role.CUSTOMER,
        )
        self.admin = User.objects.create_user(
            username="adminuser",
            email="admin@example.com",
            password="StrongPass!234",
            role=User.Role.ADMIN,
        )
        self.address = Address.objects.create(
            user=self.customer,
            label="Home",
            full_name="Alice Rahman",
            phone="01700000001",
            street_address="12 Lake Road",
            city="Dhaka",
            postal_code="1205",
            country="Bangladesh",
            is_default=True,
        )
        self.other_address = Address.objects.create(
            user=self.other_customer,
            label="Bob Home",
            full_name="Bob Khan",
            phone="01700000002",
            street_address="99 Private Ave",
            city="Chattogram",
            postal_code="4000",
            country="Bangladesh",
            is_default=True,
        )
        self.category = Category.objects.create(name="Electronics", slug="electronics")
        self.product = Product.objects.create(
            category=self.category,
            name="Mechanical Keyboard",
            slug="mechanical-keyboard",
            sku="KEY-001",
            price=Decimal("80.00"),
            stock=5,
        )
        self.cart = Cart.objects.create(user=self.customer)
        CartItem.objects.create(cart=self.cart, product=self.product, quantity=2)

    def test_checkout_creates_order_snapshot_decrements_stock_and_clears_cart(
        self,
    ) -> None:
        self.client.force_login(self.customer)
        resp = self.client.post(
            reverse("orders:checkout"),
            {
                "address_id": self.address.pk,
                "notes": "Leave at front gate",
                # Attempt price/total tampering
                "subtotal": "0.01",
                "total": "0.01",
            },
        )
        order = Order.objects.get(user=self.customer)
        self.assertRedirects(
            resp, reverse("orders:detail", kwargs={"order_number": order.order_number})
        )
        self.assertEqual(order.subtotal, Decimal("160.00"))
        self.assertEqual(order.shipping_cost, SHIPPING_FLAT_RATE)
        self.assertEqual(order.total, Decimal("160.00") + SHIPPING_FLAT_RATE)
        self.assertEqual(order.items.count(), 1)

        # Stock decremented and cart cleared
        self.product.refresh_from_db()
        self.assertEqual(self.product.stock, 3)
        self.assertEqual(self.cart.items.count(), 0)

        # Snapshot remains intact even if catalog price changes and address is deleted
        self.product.price = Decimal("999.00")
        self.product.save()
        self.address.delete()
        order.refresh_from_db()
        item = order.items.first()
        self.assertEqual(item.unit_price, Decimal("80.00"))
        self.assertEqual(order.shipping_full_name, "Alice Rahman")

    def test_checkout_fails_atomically_when_stock_is_insufficient(self) -> None:
        self.product.stock = 1
        self.product.save()
        self.client.force_login(self.customer)

        resp = self.client.post(
            reverse("orders:checkout"),
            {"address_id": self.address.pk},
        )
        self.assertRedirects(resp, reverse("cart:detail"))
        self.assertFalse(Order.objects.exists())
        self.product.refresh_from_db()
        self.assertEqual(self.product.stock, 1)
        self.assertEqual(self.cart.items.count(), 1)

    def test_checkout_blocks_selecting_another_users_address(self) -> None:
        self.client.force_login(self.customer)
        resp = self.client.post(
            reverse("orders:checkout"),
            {"address_id": self.other_address.pk},
        )
        self.assertRedirects(resp, reverse("orders:checkout"))
        self.assertFalse(Order.objects.exists())

    def test_customer_cannot_view_or_cancel_another_customers_order_idor(self) -> None:
        self.client.force_login(self.customer)
        self.client.post(reverse("orders:checkout"), {"address_id": self.address.pk})
        order = Order.objects.get(user=self.customer)

        self.client.force_login(self.other_customer)
        self.assertEqual(
            self.client.get(
                reverse("orders:detail", kwargs={"order_number": order.order_number})
            ).status_code,
            404,
        )
        self.assertEqual(
            self.client.post(
                reverse("orders:cancel", kwargs={"order_number": order.order_number})
            ).status_code,
            404,
        )
        order.refresh_from_db()
        self.assertEqual(order.status, Order.Status.PENDING)

    def test_cancel_restores_stock_once_and_blocks_cancelling_shipped_order(
        self,
    ) -> None:
        self.client.force_login(self.customer)
        self.client.post(reverse("orders:checkout"), {"address_id": self.address.pk})
        order = Order.objects.get(user=self.customer)
        self.product.refresh_from_db()
        self.assertEqual(self.product.stock, 3)

        # Cancel restores stock from 3 back to 5
        self.client.post(
            reverse("orders:cancel", kwargs={"order_number": order.order_number})
        )
        order.refresh_from_db()
        self.product.refresh_from_db()
        self.assertEqual(order.status, Order.Status.CANCELLED)
        self.assertEqual(self.product.stock, 5)

        # Second cancel must NOT double-restore stock
        self.client.post(
            reverse("orders:cancel", kwargs={"order_number": order.order_number})
        )
        self.product.refresh_from_db()
        self.assertEqual(self.product.stock, 5)

    def test_status_state_machine_and_admin_permissions(self) -> None:
        self.client.force_login(self.customer)
        self.client.post(reverse("orders:checkout"), {"address_id": self.address.pk})
        order = Order.objects.get(user=self.customer)

        # Customer cannot update order status
        cust_resp = self.client.post(
            reverse(
                "orders:update_status", kwargs={"order_number": order.order_number}
            ),
            {"status": Order.Status.PAID},
        )
        self.assertEqual(cust_resp.status_code, 403)

        # Invalid jump from pending -> delivered is rejected
        with self.assertRaises(OrderError):
            transition_order_status(order, Order.Status.DELIVERED, actor=self.admin)

        # Admin advances pending -> paid -> shipped -> delivered
        self.client.force_login(self.admin)
        for next_status in (
            Order.Status.PAID,
            Order.Status.SHIPPED,
            Order.Status.DELIVERED,
        ):
            self.client.post(
                reverse(
                    "orders:update_status",
                    kwargs={"order_number": order.order_number},
                ),
                {"status": next_status},
            )
            order.refresh_from_db()
            self.assertEqual(order.status, next_status)

        # Delivered order cannot be cancelled
        self.client.force_login(self.customer)
        self.client.post(
            reverse("orders:cancel", kwargs={"order_number": order.order_number})
        )
        order.refresh_from_db()
        self.assertEqual(order.status, Order.Status.DELIVERED)

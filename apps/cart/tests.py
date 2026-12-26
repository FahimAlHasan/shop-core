"""Tests for persistent carts, stock validation, tampering defense, and merging."""

from decimal import Decimal

from django.db import IntegrityError, transaction
from django.test import TestCase
from django.urls import reverse

from apps.accounts.models import User
from apps.cart.models import Cart, CartItem
from apps.catalog.models import Category, Product


class CartFlowAndSecurityTests(TestCase):
    """Verify cart CRUD, session persistence, login merge, and security rules."""

    def setUp(self) -> None:
        self.user = User.objects.create_user(
            username="buyer",
            email="buyer@example.com",
            password="StrongPass!234",
        )
        self.category = Category.objects.create(name="Accessories", slug="accessories")
        self.product = Product.objects.create(
            category=self.category,
            name="Leather Wallet",
            slug="leather-wallet",
            sku="ACC-001",
            price=Decimal("40.00"),
            stock=5,
        )
        self.inactive_product = Product.objects.create(
            category=self.category,
            name="Old Wallet",
            slug="old-wallet",
            sku="ACC-002",
            price=Decimal("25.00"),
            stock=5,
            is_active=False,
        )

    def test_guest_cart_persists_and_merges_on_login_capped_at_stock(self) -> None:
        # Guest adds 3 units
        self.client.post(reverse("cart:add", args=[self.product.pk]), {"quantity": 3})
        detail = self.client.get(reverse("cart:detail"))
        self.assertEqual(detail.context["subtotal"], Decimal("120.00"))
        self.assertEqual(detail.context["cart_item_count"], 3)

        # User already has 4 units in their saved DB cart
        user_cart = Cart.objects.create(user=self.user)
        CartItem.objects.create(cart=user_cart, product=self.product, quantity=4)

        # Logging in merges guest cart (3 + 4 = 7), capped at available stock (5)
        self.client.post(
            reverse("accounts:login"),
            {"username": "buyer", "password": "StrongPass!234"},
        )
        merged_item = CartItem.objects.get(cart__user=self.user, product=self.product)
        self.assertEqual(merged_item.quantity, 5)
        self.assertEqual(Cart.objects.filter(user__isnull=True).count(), 0)

    def test_tampered_price_and_total_from_client_are_ignored(self) -> None:
        self.client.force_login(self.user)
        resp = self.client.post(
            reverse("cart:add", args=[self.product.pk]),
            {
                "quantity": 2,
                "price": "0.01",
                "unit_price": "0.01",
                "subtotal": "0.02",
            },
            HTTP_X_REQUESTED_WITH="XMLHttpRequest",
            HTTP_ACCEPT="application/json",
        )
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertEqual(data["cart"]["item_count"], 2)
        # Authoritative DB price is 40.00 * 2 = 80.00, never 0.02
        self.assertEqual(data["cart"]["subtotal"], "80.00")
        self.assertEqual(data["cart"]["items"][0]["unit_price"], "40.00")

    def test_cannot_add_more_than_stock_or_inactive_product(self) -> None:
        self.client.force_login(self.user)
        over_stock = self.client.post(
            reverse("cart:add", args=[self.product.pk]),
            {"quantity": 6},
            HTTP_X_REQUESTED_WITH="XMLHttpRequest",
        )
        self.assertEqual(over_stock.status_code, 400)
        self.assertIn("Only 5 unit(s)", over_stock.json()["error"])

        inactive = self.client.post(
            reverse("cart:add", args=[self.inactive_product.pk]),
            {"quantity": 1},
            HTTP_X_REQUESTED_WITH="XMLHttpRequest",
        )
        self.assertEqual(inactive.status_code, 400)
        self.assertIn("unavailable", inactive.json()["error"])

    def test_invalid_quantities_are_rejected(self) -> None:
        self.client.force_login(self.user)
        for bad_qty in ("0", "-3", "abc"):
            resp = self.client.post(
                reverse("cart:add", args=[self.product.pk]),
                {"quantity": bad_qty},
                HTTP_X_REQUESTED_WITH="XMLHttpRequest",
            )
            self.assertEqual(resp.status_code, 400)

    def test_update_quantity_and_remove_via_ajax(self) -> None:
        self.client.force_login(self.user)
        self.client.post(reverse("cart:add", args=[self.product.pk]), {"quantity": 1})

        upd = self.client.post(
            reverse("cart:update", args=[self.product.pk]),
            {"quantity": 4},
            HTTP_X_REQUESTED_WITH="XMLHttpRequest",
        )
        self.assertEqual(upd.status_code, 200)
        self.assertEqual(upd.json()["cart"]["subtotal"], "160.00")

        # Updating to 0 removes the item cleanly
        zero = self.client.post(
            reverse("cart:update", args=[self.product.pk]),
            {"quantity": 0},
            HTTP_X_REQUESTED_WITH="XMLHttpRequest",
        )
        self.assertEqual(zero.status_code, 200)
        self.assertEqual(zero.json()["cart"]["item_count"], 0)

        # Re-add and remove explicitly
        self.client.post(reverse("cart:add", args=[self.product.pk]), {"quantity": 1})
        rem = self.client.post(
            reverse("cart:remove", args=[self.product.pk]),
            HTTP_X_REQUESTED_WITH="XMLHttpRequest",
        )
        self.assertEqual(rem.status_code, 200)
        self.assertEqual(rem.json()["cart"]["item_count"], 0)

    def test_mutations_reject_get_requests(self) -> None:
        self.assertEqual(
            self.client.get(reverse("cart:add", args=[self.product.pk])).status_code,
            405,
        )
        self.assertEqual(
            self.client.get(reverse("cart:update", args=[self.product.pk])).status_code,
            405,
        )
        self.assertEqual(
            self.client.get(reverse("cart:remove", args=[self.product.pk])).status_code,
            405,
        )

    def test_database_constraints_on_cart_item(self) -> None:
        cart = Cart.objects.create(user=self.user)
        other = Product.objects.create(
            category=self.category,
            name="Belt",
            slug="belt",
            sku="ACC-003",
            price=Decimal("30.00"),
            stock=3,
        )
        CartItem.objects.create(cart=cart, product=self.product, quantity=1)
        # Wrap each expected IntegrityError in atomic() so PostgreSQL rolls back the savepoint.
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                CartItem.objects.create(cart=cart, product=self.product, quantity=2)
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                CartItem.objects.create(cart=cart, product=other, quantity=0)

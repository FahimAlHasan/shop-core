"""Tests for the versioned DRF REST API (/api/v1/)."""

from decimal import Decimal

from django.core.cache import cache
from django.test import TestCase
from django.urls import reverse
from rest_framework.authtoken.models import Token
from rest_framework.test import APIClient

from apps.accounts.models import User
from apps.catalog.models import Category, Product
from apps.orders.models import Order


class RestAPITests(TestCase):
    """Verify API auth, RBAC, caching, cart server-side pricing, and order IDOR."""

    def setUp(self) -> None:
        cache.clear()
        self.client = APIClient()
        self.customer = User.objects.create_user(
            username="api_cust",
            email="apicust@example.com",
            password="StrongPass!234",
            role=User.Role.CUSTOMER,
        )
        self.other_customer = User.objects.create_user(
            username="api_other",
            email="apiother@example.com",
            password="StrongPass!234",
            role=User.Role.CUSTOMER,
        )
        self.admin = User.objects.create_user(
            username="api_admin",
            email="apiadmin@example.com",
            password="StrongPass!234",
            role=User.Role.ADMIN,
        )
        self.cust_token = Token.objects.create(user=self.customer)
        self.admin_token = Token.objects.create(user=self.admin)

        self.category = Category.objects.create(name="Audio", slug="audio")
        self.product = Product.objects.create(
            category=self.category,
            name="USB Microphone",
            slug="usb-microphone",
            sku="AUD-101",
            price=Decimal("75.00"),
            stock=4,
        )
        self.order = Order.objects.create(
            user=self.customer,
            status=Order.Status.PENDING,
            shipping_full_name="API Cust",
            shipping_phone="01700000001",
            shipping_street_address="1 Main St",
            shipping_city="Dhaka",
            shipping_postal_code="1205",
            shipping_country="Bangladesh",
            subtotal=Decimal("75.00"),
            shipping_cost=Decimal("5.00"),
            total=Decimal("80.00"),
        )

    def test_token_authentication_endpoint(self) -> None:
        bad = self.client.post(
            reverse("api:token"),
            {"username": "api_cust", "password": "wrong"},
        )
        self.assertEqual(bad.status_code, 400)

        good = self.client.post(
            reverse("api:token"),
            {"username": "api_cust", "password": "StrongPass!234"},
        )
        self.assertEqual(good.status_code, 200)
        self.assertEqual(good.data["token"], self.cust_token.key)

    def test_public_catalog_list_and_cache_invalidation(self) -> None:
        cats_url = reverse("api:categories")
        first = self.client.get(cats_url)
        self.assertEqual(first.status_code, 200)
        self.assertEqual(first.data["count"], 1)

        # Customer cannot create categories
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {self.cust_token.key}")
        denied = self.client.post(cats_url, {"name": "Blocked", "slug": "blocked"})
        self.assertEqual(denied.status_code, 403)

        # Admin creates category -> cache invalidated immediately
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {self.admin_token.key}")
        created = self.client.post(
            cats_url,
            {"name": "Keyboards", "slug": "keyboards"},
            format="json",
        )
        self.assertEqual(created.status_code, 201)
        self.assertTrue(created.data["is_active"])

        refreshed = self.client.get(cats_url)
        self.assertEqual(refreshed.data["count"], 2)

    def test_cart_api_requires_auth_and_computes_prices_server_side(self) -> None:
        add_url = reverse("api:cart_add")
        anon = self.client.post(add_url, {"product_id": self.product.pk, "quantity": 1})
        self.assertEqual(anon.status_code, 401)

        self.client.credentials(HTTP_AUTHORIZATION=f"Token {self.cust_token.key}")
        resp = self.client.post(
            add_url,
            {
                "product_id": self.product.pk,
                "quantity": 2,
                "price": "0.01",  # Ignored by server
            },
        )
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.data["item_count"], 2)
        self.assertEqual(resp.data["subtotal"], "150.00")

        # Over-stock returns 400
        too_many = self.client.post(
            add_url, {"product_id": self.product.pk, "quantity": 5}
        )
        self.assertEqual(too_many.status_code, 400)

    def test_orders_api_enforces_object_level_idor_protection(self) -> None:
        detail_url = reverse("api:order_detail", args=[self.order.order_number])

        # Anonymous blocked
        self.assertEqual(self.client.get(detail_url).status_code, 401)

        # Another customer gets 403 Forbidden
        other_token = Token.objects.create(user=self.other_customer)
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {other_token.key}")
        self.assertEqual(self.client.get(detail_url).status_code, 403)

        # Owner can read
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {self.cust_token.key}")
        ok = self.client.get(detail_url)
        self.assertEqual(ok.status_code, 200)
        self.assertEqual(ok.data["order_number"], self.order.order_number)

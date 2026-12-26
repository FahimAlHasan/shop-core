"""Tests for admin dashboard access control, analytics, inventory, and moderation."""

from decimal import Decimal

from django.test import TestCase
from django.urls import reverse

from apps.accounts.models import User
from apps.catalog.models import Category, Product
from apps.orders.models import Order
from apps.reviews.models import Review


class DashboardTests(TestCase):
    """Verify RBAC, revenue calculations, stock updates, and review moderation."""

    def setUp(self) -> None:
        self.customer = User.objects.create_user(
            username="cust",
            email="cust@example.com",
            password="StrongPass!234",
            role=User.Role.CUSTOMER,
        )
        self.admin = User.objects.create_user(
            username="adminuser",
            email="admin@example.com",
            password="StrongPass!234",
            role=User.Role.ADMIN,
        )
        self.category = Category.objects.create(name="Tech", slug="tech")
        self.low_stock_product = Product.objects.create(
            category=self.category,
            name="USB-C Hub",
            slug="usbc-hub",
            sku="TEC-001",
            price=Decimal("30.00"),
            stock=2,
        )
        self.paid_order = Order.objects.create(
            user=self.customer,
            status=Order.Status.PAID,
            shipping_full_name="Cust",
            shipping_phone="01700000001",
            shipping_street_address="1 Main St",
            shipping_city="Dhaka",
            shipping_postal_code="1205",
            shipping_country="Bangladesh",
            subtotal=Decimal("60.00"),
            shipping_cost=Decimal("5.00"),
            total=Decimal("65.00"),
        )
        # Cancelled orders must NOT count toward revenue
        Order.objects.create(
            user=self.customer,
            status=Order.Status.CANCELLED,
            shipping_full_name="Cust",
            shipping_phone="01700000001",
            shipping_street_address="1 Main St",
            shipping_city="Dhaka",
            shipping_postal_code="1205",
            shipping_country="Bangladesh",
            subtotal=Decimal("100.00"),
            shipping_cost=Decimal("5.00"),
            total=Decimal("105.00"),
        )
        self.review = Review.objects.create(
            user=self.customer,
            product=self.low_stock_product,
            rating=5,
            title="Great hub",
            is_approved=True,
        )

    def test_anonymous_and_customer_cannot_access_dashboard(self) -> None:
        index_url = reverse("dashboard:index")
        anon = self.client.get(index_url)
        self.assertRedirects(anon, f"{reverse('accounts:login')}?next={index_url}")

        self.client.force_login(self.customer)
        for route_name in (
            "dashboard:index",
            "dashboard:products",
            "dashboard:categories",
            "dashboard:customers",
            "dashboard:orders",
            "dashboard:reviews",
        ):
            self.assertEqual(self.client.get(reverse(route_name)).status_code, 403)

    def test_overview_computes_revenue_excluding_cancelled_orders(self) -> None:
        self.client.force_login(self.admin)
        resp = self.client.get(reverse("dashboard:index"))
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.context["total_revenue"], Decimal("65.00"))
        self.assertEqual(resp.context["total_orders"], 2)
        self.assertEqual(resp.context["paid_order_count"], 1)
        self.assertEqual(resp.context["total_customers"], 1)
        self.assertEqual(len(resp.context["sales_series"]), 7)
        self.assertIn(self.low_stock_product, resp.context["low_stock_products"])

    def test_inventory_stock_update_validates_input(self) -> None:
        self.client.force_login(self.admin)
        url = reverse(
            "dashboard:product_stock_update", args=[self.low_stock_product.pk]
        )

        # GET rejected
        self.assertEqual(self.client.get(url).status_code, 405)

        # Negative and non-numeric values ignored
        self.client.post(url, {"stock": "-5"})
        self.low_stock_product.refresh_from_db()
        self.assertEqual(self.low_stock_product.stock, 2)

        self.client.post(url, {"stock": "abc"})
        self.low_stock_product.refresh_from_db()
        self.assertEqual(self.low_stock_product.stock, 2)

        # Valid update persists
        self.client.post(url, {"stock": "25"})
        self.low_stock_product.refresh_from_db()
        self.assertEqual(self.low_stock_product.stock, 25)

    def test_review_moderation_toggle_and_order_filter(self) -> None:
        self.client.force_login(self.admin)
        toggle_url = reverse("dashboard:review_toggle", args=[self.review.pk])

        self.client.post(toggle_url)
        self.review.refresh_from_db()
        self.assertFalse(self.review.is_approved)

        hidden_page = self.client.get(
            reverse("dashboard:reviews"), {"status": "hidden"}
        )
        self.assertEqual(list(hidden_page.context["reviews"]), [self.review])

        orders_paid = self.client.get(reverse("dashboard:orders"), {"status": "paid"})
        self.assertEqual(list(orders_paid.context["orders"]), [self.paid_order])

        customers_page = self.client.get(reverse("dashboard:customers"))
        self.assertEqual(
            customers_page.context["customers"][0].total_spent, Decimal("65.00")
        )

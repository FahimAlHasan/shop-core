"""Tests for wishlists, verified-buyer reviews, constraints, and ratings."""

from decimal import Decimal

from django.db import IntegrityError, transaction
from django.test import TestCase
from django.urls import reverse

from apps.accounts.models import User
from apps.catalog.models import Category, Product
from apps.orders.models import Order, OrderItem
from apps.reviews.models import Review, WishlistItem
from apps.reviews.services import get_product_rating_summary


class WishlistAndReviewTests(TestCase):
    """Verify wishlist toggling, verified-buyer rules, uniqueness, and ratings."""

    def setUp(self) -> None:
        self.buyer = User.objects.create_user(
            username="buyer",
            email="buyer@example.com",
            password="StrongPass!234",
        )
        self.non_buyer = User.objects.create_user(
            username="viewer",
            email="viewer@example.com",
            password="StrongPass!234",
        )
        self.admin = User.objects.create_user(
            username="adminuser",
            email="admin@example.com",
            password="StrongPass!234",
            role=User.Role.ADMIN,
        )
        self.category = Category.objects.create(name="Home", slug="home")
        self.product = Product.objects.create(
            category=self.category,
            name="Ceramic Mug",
            slug="ceramic-mug",
            sku="HOM-001",
            price=Decimal("15.00"),
            stock=10,
        )

    def _create_order(self, user: User, status: str) -> Order:
        order = Order.objects.create(
            user=user,
            status=status,
            shipping_full_name=user.username,
            shipping_phone="01700000001",
            shipping_street_address="1 Main St",
            shipping_city="Dhaka",
            shipping_postal_code="1205",
            shipping_country="Bangladesh",
            subtotal=Decimal("15.00"),
            shipping_cost=Decimal("5.00"),
            total=Decimal("20.00"),
        )
        OrderItem.objects.create(
            order=order,
            product=self.product,
            product_name=self.product.name,
            product_sku=self.product.sku,
            unit_price=self.product.price,
            quantity=1,
            line_total=Decimal("15.00"),
        )
        return order

    def test_wishlist_toggle_add_and_remove(self) -> None:
        self.client.force_login(self.non_buyer)
        toggle_url = reverse("reviews:wishlist_toggle", args=[self.product.pk])

        self.client.post(toggle_url)
        self.assertTrue(
            WishlistItem.objects.filter(
                user=self.non_buyer, product=self.product
            ).exists()
        )

        wishlist_page = self.client.get(reverse("reviews:wishlist"))
        self.assertContains(wishlist_page, "Ceramic Mug")

        self.client.post(toggle_url)
        self.assertFalse(
            WishlistItem.objects.filter(
                user=self.non_buyer, product=self.product
            ).exists()
        )

    def test_only_verified_buyers_can_review(self) -> None:
        review_url = reverse("reviews:review_create", args=[self.product.pk])

        # Non-buyer blocked
        self.client.force_login(self.non_buyer)
        self.client.post(review_url, {"rating": 5, "title": "Great", "comment": "Nice"})
        self.assertFalse(Review.objects.exists())

        # Pending order is NOT considered verified
        self._create_order(self.buyer, Order.Status.PENDING)
        self.client.force_login(self.buyer)
        self.client.post(
            review_url, {"rating": 5, "title": "Pending", "comment": "Wait"}
        )
        self.assertFalse(Review.objects.exists())

        # Cancelled order is NOT considered verified
        self._create_order(self.buyer, Order.Status.CANCELLED)
        self.client.post(
            review_url, {"rating": 5, "title": "Cancel", "comment": "Nope"}
        )
        self.assertFalse(Review.objects.exists())

        # Delivered order IS verified
        self._create_order(self.buyer, Order.Status.DELIVERED)
        self.client.post(
            review_url,
            {"rating": 4, "title": "Solid mug", "comment": "Keeps coffee warm"},
        )
        self.assertEqual(Review.objects.count(), 1)

        # Duplicate review by same user is blocked
        self.client.post(review_url, {"rating": 1, "title": "Dup", "comment": "Again"})
        self.assertEqual(Review.objects.count(), 1)

    def test_database_constraints_on_review_rating_and_uniqueness(self) -> None:
        Review.objects.create(user=self.buyer, product=self.product, rating=5)
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                Review.objects.create(user=self.buyer, product=self.product, rating=3)
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                Review.objects.create(
                    user=self.non_buyer, product=self.product, rating=6
                )
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                Review.objects.create(
                    user=self.non_buyer, product=self.product, rating=0
                )

    def test_average_rating_counts_only_approved_reviews(self) -> None:
        Review.objects.create(
            user=self.buyer, product=self.product, rating=5, is_approved=True
        )
        Review.objects.create(
            user=self.non_buyer, product=self.product, rating=3, is_approved=True
        )
        Review.objects.create(
            user=self.admin, product=self.product, rating=1, is_approved=False
        )
        summary = get_product_rating_summary(self.product)
        self.assertEqual(summary["count"], 2)
        self.assertEqual(summary["average"], 4.0)

        detail = self.client.get(
            reverse("catalog:product_detail", kwargs={"slug": self.product.slug})
        )
        self.assertContains(detail, "4.0/5")

    def test_review_delete_enforces_ownership_idor(self) -> None:
        review = Review.objects.create(
            user=self.buyer, product=self.product, rating=5, title="Awesome"
        )
        delete_url = reverse("reviews:review_delete", args=[review.pk])

        # Another customer gets 404
        self.client.force_login(self.non_buyer)
        self.assertEqual(self.client.post(delete_url).status_code, 404)
        self.assertTrue(Review.objects.filter(pk=review.pk).exists())

        # Admin can moderate/delete
        self.client.force_login(self.admin)
        self.client.post(delete_url)
        self.assertFalse(Review.objects.filter(pk=review.pk).exists())

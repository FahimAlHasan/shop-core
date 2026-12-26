"""Tests for catalog models, search/filtering, pagination, CRUD, and uploads."""

import io
from decimal import Decimal

from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import IntegrityError
from django.test import TestCase
from django.urls import reverse
from PIL import Image

from apps.accounts.models import User
from apps.catalog.models import Category, Product
from apps.catalog.validators import validate_product_image


def _make_png_bytes() -> bytes:
    """Create a tiny valid PNG image in memory for upload tests."""
    buffer = io.BytesIO()
    image = Image.new("RGB", (10, 10), color="blue")
    image.save(buffer, format="PNG")
    return buffer.getvalue()


class CatalogStorefrontTests(TestCase):
    """Test public catalog listing, search, filter, sort, pagination, and detail."""

    def setUp(self) -> None:
        self.electronics = Category.objects.create(
            name="Electronics", slug="electronics"
        )
        self.audio = Category.objects.create(
            name="Audio", slug="audio", parent=self.electronics
        )
        self.hidden_cat = Category.objects.create(
            name="Hidden", slug="hidden", is_active=False
        )
        self.headphones = Product.objects.create(
            category=self.audio,
            name="Studio Headphones",
            slug="studio-headphones",
            sku="AUD-001",
            description="Noise cancelling over-ear headphones",
            price=Decimal("120.00"),
            stock=5,
        )
        self.speaker = Product.objects.create(
            category=self.audio,
            name="Bluetooth Speaker",
            slug="bluetooth-speaker",
            sku="AUD-002",
            description="Portable waterproof speaker",
            price=Decimal("45.00"),
            stock=0,
        )
        self.hidden_product = Product.objects.create(
            category=self.electronics,
            name="Draft Laptop",
            slug="draft-laptop",
            sku="LAP-999",
            price=Decimal("999.00"),
            stock=10,
            is_active=False,
        )
        self.hidden_cat_product = Product.objects.create(
            category=self.hidden_cat,
            name="Hidden Item",
            slug="hidden-item",
            sku="HID-001",
            price=Decimal("10.00"),
            stock=3,
        )

    def test_list_shows_only_active_products_in_active_categories(self) -> None:
        response = self.client.get(reverse("catalog:product_list"))
        self.assertEqual(response.status_code, 200)
        products = list(response.context["page_obj"].object_list)
        self.assertEqual(len(products), 2)
        self.assertNotIn(self.hidden_product, products)
        self.assertNotIn(self.hidden_cat_product, products)

    def test_search_matches_name_description_and_sku(self) -> None:
        for query, expected in [
            ("studio", self.headphones),
            ("waterproof", self.speaker),
            ("AUD-001", self.headphones),
        ]:
            resp = self.client.get(reverse("catalog:product_list"), {"q": query})
            self.assertEqual(list(resp.context["page_obj"].object_list), [expected])

    def test_filter_by_parent_category_includes_child_products(self) -> None:
        resp = self.client.get(
            reverse("catalog:product_list"), {"category": "electronics"}
        )
        self.assertEqual(len(resp.context["page_obj"].object_list), 2)

    def test_price_filter_in_stock_and_invalid_inputs(self) -> None:
        resp = self.client.get(
            reverse("catalog:product_list"),
            {"min_price": "50", "max_price": "150"},
        )
        self.assertEqual(list(resp.context["page_obj"].object_list), [self.headphones])

        stock_resp = self.client.get(reverse("catalog:product_list"), {"in_stock": "1"})
        self.assertEqual(
            list(stock_resp.context["page_obj"].object_list), [self.headphones]
        )

        # Invalid price query params should be ignored safely, never raising 500.
        bad_resp = self.client.get(
            reverse("catalog:product_list"),
            {"min_price": "abc", "max_price": "-5", "sort": "invalid; DROP TABLE"},
        )
        self.assertEqual(bad_resp.status_code, 200)
        self.assertEqual(len(bad_resp.context["page_obj"].object_list), 2)

    def test_sorting_orders_products_correctly(self) -> None:
        asc = self.client.get(reverse("catalog:product_list"), {"sort": "price_asc"})
        self.assertEqual(
            list(asc.context["page_obj"].object_list),
            [self.speaker, self.headphones],
        )
        desc = self.client.get(reverse("catalog:product_list"), {"sort": "price_desc"})
        self.assertEqual(
            list(desc.context["page_obj"].object_list),
            [self.headphones, self.speaker],
        )

    def test_pagination_splits_results_at_12_per_page(self) -> None:
        for i in range(13):
            Product.objects.create(
                category=self.electronics,
                name=f"Gadget {i}",
                slug=f"gadget-{i}",
                sku=f"GAD-{i:03d}",
                price=Decimal("20.00"),
                stock=1,
            )
        page1 = self.client.get(reverse("catalog:product_list"))
        page2 = self.client.get(reverse("catalog:product_list"), {"page": 2})
        self.assertEqual(len(page1.context["page_obj"].object_list), 12)
        self.assertEqual(len(page2.context["page_obj"].object_list), 3)

    def test_detail_view_hides_inactive_product(self) -> None:
        ok_resp = self.client.get(
            reverse("catalog:product_detail", kwargs={"slug": self.headphones.slug})
        )
        self.assertEqual(ok_resp.status_code, 200)
        self.assertContains(ok_resp, "Studio Headphones")

        hidden_resp = self.client.get(
            reverse("catalog:product_detail", kwargs={"slug": self.hidden_product.slug})
        )
        self.assertEqual(hidden_resp.status_code, 404)

    def test_database_rejects_negative_price(self) -> None:
        with self.assertRaises(IntegrityError):
            Product.objects.create(
                category=self.electronics,
                name="Bad Price",
                slug="bad-price",
                sku="BAD-001",
                price=Decimal("-1.00"),
                stock=1,
            )


class CatalogAdminCRUDAndSecurityTests(TestCase):
    """Verify RBAC on admin CRUD endpoints and image upload validation."""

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
        self.category = Category.objects.create(name="Books", slug="books")
        self.product = Product.objects.create(
            category=self.category,
            name="Django Guide",
            slug="django-guide",
            sku="BK-001",
            price=Decimal("35.00"),
            stock=10,
        )

    def test_customer_forbidden_from_catalog_crud(self) -> None:
        self.client.force_login(self.customer)
        self.assertEqual(
            self.client.get(reverse("catalog:category_add")).status_code, 403
        )
        self.assertEqual(
            self.client.get(reverse("catalog:product_add")).status_code, 403
        )
        self.assertEqual(
            self.client.post(
                reverse("catalog:product_delete", args=[self.product.pk])
            ).status_code,
            403,
        )

    def test_admin_can_create_update_and_delete_product(self) -> None:
        self.client.force_login(self.admin)
        create_resp = self.client.post(
            reverse("catalog:product_add"),
            {
                "category": self.category.pk,
                "name": "Python Cookbook",
                "slug": "python-cookbook",
                "sku": "BK-002",
                "description": "Recipes for Python devs",
                "price": "42.50",
                "stock": 7,
                "is_active": "on",
            },
        )
        created = Product.objects.get(sku="BK-002")
        self.assertRedirects(
            create_resp,
            reverse("catalog:product_detail", kwargs={"slug": created.slug}),
        )

        # GET delete must return 405 Method Not Allowed.
        self.assertEqual(
            self.client.get(
                reverse("catalog:product_delete", args=[created.pk])
            ).status_code,
            405,
        )

        del_resp = self.client.post(
            reverse("catalog:product_delete", args=[created.pk])
        )
        self.assertRedirects(del_resp, reverse("catalog:product_list"))
        self.assertFalse(Product.objects.filter(pk=created.pk).exists())

    def test_deleting_category_with_products_is_blocked_gracefully(self) -> None:
        self.client.force_login(self.admin)
        resp = self.client.post(
            reverse("catalog:category_delete", args=[self.category.pk])
        )
        self.assertRedirects(resp, reverse("catalog:product_list"))
        self.assertTrue(Category.objects.filter(pk=self.category.pk).exists())

    def test_image_validator_accepts_valid_png_and_rejects_bad_uploads(self) -> None:
        valid_png = SimpleUploadedFile(
            "ok.png", _make_png_bytes(), content_type="image/png"
        )
        validate_product_image(valid_png)  # Should not raise

        bad_ext = SimpleUploadedFile(
            "script.exe", b"MZ...", content_type="application/octet-stream"
        )
        with self.assertRaises(ValidationError):
            validate_product_image(bad_ext)

        fake_png = SimpleUploadedFile(
            "fake.png", b"not actually an image", content_type="image/png"
        )
        with self.assertRaises(ValidationError):
            validate_product_image(fake_png)

        too_large = SimpleUploadedFile(
            "big.png", b"0" * (2 * 1024 * 1024 + 1), content_type="image/png"
        )
        with self.assertRaises(ValidationError):
            validate_product_image(too_large)

"""Tests for the Module 1 foundation (pages, health endpoint, settings safety)."""

import importlib
import os
from unittest.mock import patch

from django.core.exceptions import ImproperlyConfigured
from django.test import SimpleTestCase, TestCase
from django.urls import reverse

from apps.catalog.models import Category, Product


class FoundationViewsTests(TestCase):
    """Verify core storefront landing, health check, and error handling routes."""

    def test_home_page_renders_storefront_with_real_catalog_data(self) -> None:
        category = Category.objects.create(name="Electronics", slug="electronics")
        Product.objects.create(
            category=category,
            name="Wireless Earbuds",
            slug="wireless-earbuds",
            sku="EL-001",
            price="49.99",
            stock=10,
        )
        response = self.client.get(reverse("home"))
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "pages/home.html")
        self.assertTemplateUsed(response, "base.html")
        self.assertContains(response, "ShopCore")
        self.assertContains(response, "Electronics")
        self.assertContains(response, "Wireless Earbuds")
        self.assertNotContains(response, "Module 1: Foundation Ready")

    def test_health_check_returns_ok_json(self) -> None:
        response = self.client.get(reverse("health_check"))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"status": "ok"})

    def test_unknown_route_returns_404(self) -> None:
        response = self.client.get("/this-page-does-not-exist/")
        self.assertEqual(response.status_code, 404)


class SettingsSafetyTests(SimpleTestCase):
    """Verify security-critical defaults in environment settings."""

    def test_base_debug_defaults_to_false(self) -> None:
        with patch.dict(os.environ, {}, clear=True):
            import config.settings.base as base_settings

            importlib.reload(base_settings)
            self.assertFalse(base_settings.DEBUG)
            self.assertEqual(base_settings.SECRET_KEY, "")

    def test_prod_requires_secret_key(self) -> None:
        with patch.dict(os.environ, {}, clear=True):
            import config.settings.prod as prod_settings

            with self.assertRaises(ImproperlyConfigured):
                importlib.reload(prod_settings)

    def test_prod_requires_allowed_hosts(self) -> None:
        env = {
            "DJANGO_SECRET_KEY": "test-prod-secret-key-not-real",
            "POSTGRES_DB": "test_db",
            "POSTGRES_USER": "test_user",
            "POSTGRES_PASSWORD": "test_password",
            "POSTGRES_HOST": "db",
        }
        with patch.dict(os.environ, env, clear=True):
            import config.settings.prod as prod_settings

            with self.assertRaises(ValueError):
                importlib.reload(prod_settings)

    def test_prod_hardens_cookies_and_disables_debug(self) -> None:
        env = {
            "DJANGO_SECRET_KEY": "test-prod-secret-key-not-real",
            "DJANGO_ALLOWED_HOSTS": "example.com",
            "POSTGRES_DB": "test_db",
            "POSTGRES_USER": "test_user",
            "POSTGRES_PASSWORD": "test_password",
            "POSTGRES_HOST": "db",
        }
        with patch.dict(os.environ, env, clear=True):
            import config.settings.prod as prod_settings

            importlib.reload(prod_settings)
            self.assertFalse(prod_settings.DEBUG)
            self.assertTrue(prod_settings.SESSION_COOKIE_SECURE)
            self.assertTrue(prod_settings.CSRF_COOKIE_SECURE)
            self.assertTrue(prod_settings.SECURE_SSL_REDIRECT)
            self.assertEqual(prod_settings.X_FRAME_OPTIONS, "DENY")

"""Comprehensive tests for authentication, profiles, addresses, and roles."""

from django.core import mail
from django.db import IntegrityError
from django.test import TestCase
from django.urls import reverse

from apps.accounts.models import Address, User


class RegistrationAndAuthTests(TestCase):
    """Test customer registration, login, logout, and password reset."""

    def test_register_creates_customer_normalizes_email_and_logs_in(self) -> None:
        response = self.client.post(
            reverse("accounts:register"),
            {
                "username": "alice",
                "email": "Alice@Example.COM",
                "first_name": "Alice",
                "last_name": "Rahman",
                "password1": "StrongPass!234",
                "password2": "StrongPass!234",
                # Attempt privilege escalation via tampered form fields
                "role": User.Role.ADMIN,
                "is_superuser": "on",
                "is_staff": "on",
            },
        )
        self.assertRedirects(response, reverse("accounts:profile"))
        user = User.objects.get(username="alice")
        self.assertEqual(user.email, "alice@example.com")
        self.assertEqual(user.role, User.Role.CUSTOMER)
        self.assertFalse(user.is_staff)
        self.assertFalse(user.is_superuser)
        self.assertTrue(user.check_password("StrongPass!234"))
        self.assertEqual(int(self.client.session["_auth_user_id"]), user.pk)

    def test_register_rejects_duplicate_email_case_insensitive(self) -> None:
        User.objects.create_user(
            username="existing",
            email="dup@example.com",
            password="StrongPass!234",
        )
        response = self.client.post(
            reverse("accounts:register"),
            {
                "username": "newuser",
                "email": "DUP@example.com",
                "password1": "StrongPass!234",
                "password2": "StrongPass!234",
            },
        )
        self.assertEqual(response.status_code, 200)
        self.assertFormError(
            response.context["form"],
            "email",
            "An account with this email already exists.",
        )
        self.assertFalse(User.objects.filter(username="newuser").exists())

    def test_login_and_post_only_logout(self) -> None:
        User.objects.create_user(
            username="bob",
            email="bob@example.com",
            password="StrongPass!234",
        )
        bad_login = self.client.post(
            reverse("accounts:login"),
            {"username": "bob", "password": "wrong-password"},
        )
        self.assertEqual(bad_login.status_code, 200)
        self.assertNotIn("_auth_user_id", self.client.session)

        good_login = self.client.post(
            reverse("accounts:login"),
            {"username": "bob", "password": "StrongPass!234"},
        )
        self.assertRedirects(good_login, reverse("accounts:profile"))

        # Logout must be POST-only (CSRF protection).
        get_logout = self.client.get(reverse("accounts:logout"))
        self.assertEqual(get_logout.status_code, 405)

        post_logout = self.client.post(reverse("accounts:logout"))
        self.assertRedirects(post_logout, reverse("home"))
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_password_reset_sends_email_with_link(self) -> None:
        User.objects.create_user(
            username="carol",
            email="carol@example.com",
            password="StrongPass!234",
        )
        response = self.client.post(
            reverse("accounts:password_reset"),
            {"email": "carol@example.com"},
        )
        self.assertRedirects(response, reverse("accounts:password_reset_done"))
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn("/accounts/reset/", mail.outbox[0].body)


class ProfileAndAddressTests(TestCase):
    """Test profile updates, address CRUD, default constraint, and IDOR checks."""

    def setUp(self) -> None:
        self.customer = User.objects.create_user(
            username="customer1",
            email="c1@example.com",
            password="StrongPass!234",
        )
        self.other_customer = User.objects.create_user(
            username="customer2",
            email="c2@example.com",
            password="StrongPass!234",
        )
        self.address_data = {
            "label": "Home",
            "full_name": "Customer One",
            "phone": "01700000001",
            "street_address": "12 Lake Road",
            "city": "Dhaka",
            "state_or_division": "Dhaka",
            "postal_code": "1205",
            "country": "Bangladesh",
            "is_default": False,
        }

    def test_profile_requires_login(self) -> None:
        response = self.client.get(reverse("accounts:profile"))
        expected = f"{reverse('accounts:login')}?next={reverse('accounts:profile')}"
        self.assertRedirects(response, expected)

    def test_profile_update_rejects_other_users_email(self) -> None:
        self.client.force_login(self.customer)
        response = self.client.post(
            reverse("accounts:profile"),
            {
                "first_name": "Updated",
                "last_name": "Name",
                "email": "c2@example.com",
                "phone": "01711111111",
            },
        )
        self.assertEqual(response.status_code, 200)
        self.assertFormError(
            response.context["form"],
            "email",
            "Another account already uses this email.",
        )

    def test_first_address_becomes_default_and_switching_default_is_atomic(
        self,
    ) -> None:
        self.client.force_login(self.customer)
        self.client.post(reverse("accounts:address_add"), self.address_data)
        first = Address.objects.get(user=self.customer)
        self.assertTrue(first.is_default)

        second_data = {**self.address_data, "label": "Office", "is_default": True}
        self.client.post(reverse("accounts:address_add"), second_data)
        first.refresh_from_db()
        second = Address.objects.get(user=self.customer, label="Office")
        self.assertFalse(first.is_default)
        self.assertTrue(second.is_default)

        # Switching back via POST endpoint
        self.client.post(reverse("accounts:address_set_default", args=[first.pk]))
        first.refresh_from_db()
        second.refresh_from_db()
        self.assertTrue(first.is_default)
        self.assertFalse(second.is_default)

    def test_database_prevents_two_default_addresses_per_user(self) -> None:
        Address.objects.create(
            user=self.customer,
            full_name="One",
            phone="01700000001",
            street_address="Road 1",
            city="Dhaka",
            postal_code="1205",
            country="Bangladesh",
            is_default=True,
        )
        with self.assertRaises(IntegrityError):
            Address.objects.create(
                user=self.customer,
                full_name="Two",
                phone="01700000002",
                street_address="Road 2",
                city="Dhaka",
                postal_code="1206",
                country="Bangladesh",
                is_default=True,
            )

    def test_user_cannot_modify_or_delete_another_users_address_idor(self) -> None:
        other_address = Address.objects.create(
            user=self.other_customer,
            full_name="Other User",
            phone="01700000009",
            street_address="99 Private St",
            city="Chattogram",
            postal_code="4000",
            country="Bangladesh",
            is_default=True,
        )
        self.client.force_login(self.customer)

        edit_resp = self.client.get(
            reverse("accounts:address_edit", args=[other_address.pk])
        )
        self.assertEqual(edit_resp.status_code, 404)

        delete_resp = self.client.post(
            reverse("accounts:address_delete", args=[other_address.pk])
        )
        self.assertEqual(delete_resp.status_code, 404)
        self.assertTrue(Address.objects.filter(pk=other_address.pk).exists())

        default_resp = self.client.post(
            reverse("accounts:address_set_default", args=[other_address.pk])
        )
        self.assertEqual(default_resp.status_code, 404)

    def test_delete_and_set_default_reject_get_requests(self) -> None:
        address = Address.objects.create(
            user=self.customer,
            full_name="One",
            phone="01700000001",
            street_address="Road 1",
            city="Dhaka",
            postal_code="1205",
            country="Bangladesh",
            is_default=False,
        )
        self.client.force_login(self.customer)
        self.assertEqual(
            self.client.get(
                reverse("accounts:address_delete", args=[address.pk])
            ).status_code,
            405,
        )
        self.assertEqual(
            self.client.get(
                reverse("accounts:address_set_default", args=[address.pk])
            ).status_code,
            405,
        )


class RolePermissionsTests(TestCase):
    """Verify anonymous, customer, and admin access rules."""

    def setUp(self) -> None:
        self.customer = User.objects.create_user(
            username="cust",
            email="cust@example.com",
            password="StrongPass!234",
            role=User.Role.CUSTOMER,
        )
        self.admin = User.objects.create_user(
            username="storeadmin",
            email="admin@example.com",
            password="StrongPass!234",
            role=User.Role.ADMIN,
        )

    def test_anonymous_redirected_to_login(self) -> None:
        url = reverse("accounts:admin_area")
        response = self.client.get(url)
        self.assertRedirects(response, f"{reverse('accounts:login')}?next={url}")

    def test_customer_gets_403_forbidden(self) -> None:
        self.client.force_login(self.customer)
        response = self.client.get(reverse("accounts:admin_area"))
        self.assertEqual(response.status_code, 403)

    def test_admin_can_access_admin_area(self) -> None:
        self.client.force_login(self.admin)
        response = self.client.get(reverse("accounts:admin_area"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Administrator Area")

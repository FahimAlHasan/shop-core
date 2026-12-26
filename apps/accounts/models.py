"""Database models for user accounts, roles, and shipping addresses."""

from django.conf import settings
from django.contrib.auth.models import AbstractUser
from django.db import models, transaction
from django.db.models import Q


class User(AbstractUser):
    """Custom user model with explicit role support.

    Inheriting from AbstractUser preserves Django's built-in authentication,
    password hashing, permissions, and admin integration while letting us
    enforce unique emails and application-level roles from day one.
    """

    class Role(models.TextChoices):
        CUSTOMER = "customer", "Customer"
        ADMIN = "admin", "Administrator"

    email = models.EmailField(unique=True)
    phone = models.CharField(max_length=20, blank=True)
    role = models.CharField(
        max_length=20,
        choices=Role.choices,
        default=Role.CUSTOMER,
        db_index=True,
    )

    @property
    def is_admin_role(self) -> bool:
        """Return True if the user has administrator privileges."""
        return self.role == self.Role.ADMIN or self.is_superuser

    def __str__(self) -> str:
        return self.username


class Address(models.Model):
    """Shipping address owned by a single user.

    A partial UniqueConstraint guarantees at the database level that each
    user can have at most one default shipping address at any time.
    """

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="addresses",
    )
    label = models.CharField(
        max_length=50,
        blank=True,
        help_text="Optional label such as Home or Office.",
    )
    full_name = models.CharField(max_length=120)
    phone = models.CharField(max_length=20)
    street_address = models.CharField(max_length=255)
    city = models.CharField(max_length=100)
    state_or_division = models.CharField(max_length=100, blank=True)
    postal_code = models.CharField(max_length=20)
    country = models.CharField(max_length=100, default="Bangladesh")
    is_default = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name_plural = "addresses"
        ordering = ["-is_default", "-updated_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["user"],
                condition=Q(is_default=True),
                name="unique_default_address_per_user",
            )
        ]

    def set_as_default(self) -> None:
        """Atomically make this address the user's sole default address."""
        with transaction.atomic():
            Address.objects.filter(user=self.user, is_default=True).exclude(
                pk=self.pk
            ).update(is_default=False)
            if not self.is_default:
                self.is_default = True
                self.save(update_fields=["is_default", "updated_at"])

    def formatted_summary(self) -> str:
        """Return a single-line readable shipping address summary."""
        parts = [
            self.street_address,
            self.city,
            self.state_or_division,
            self.postal_code,
            self.country,
        ]
        return ", ".join(part for part in parts if part)

    def __str__(self) -> str:
        prefix = f"{self.label}: " if self.label else ""
        return f"{prefix}{self.full_name}, {self.city}"

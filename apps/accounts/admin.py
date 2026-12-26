"""Django admin registrations for User and Address."""

from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin

from apps.accounts.models import Address, User


@admin.register(User)
class UserAdmin(BaseUserAdmin):
    """Extend Django's built-in UserAdmin with role and phone fields."""

    list_display = ("username", "email", "role", "is_staff", "is_active")
    list_filter = ("role", "is_staff", "is_active")
    fieldsets = BaseUserAdmin.fieldsets + (
        ("Store Profile", {"fields": ("role", "phone")}),
    )
    add_fieldsets = BaseUserAdmin.add_fieldsets + (
        ("Store Profile", {"fields": ("email", "role", "phone")}),
    )


@admin.register(Address)
class AddressAdmin(admin.ModelAdmin):
    """Manage customer shipping addresses in Django admin."""

    list_display = ("user", "label", "full_name", "city", "country", "is_default")
    list_filter = ("country", "is_default")
    search_fields = ("user__username", "full_name", "city", "postal_code")

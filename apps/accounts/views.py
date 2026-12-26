"""Views for registration, profile management, and shipping addresses."""

from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.http import HttpRequest, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from apps.accounts.forms import AddressForm, ProfileUpdateForm, RegistrationForm
from apps.accounts.models import Address
from apps.accounts.permissions import admin_required


def register_view(request: HttpRequest) -> HttpResponse:
    """Register a new customer account and sign them in."""
    if request.user.is_authenticated:
        return redirect("accounts:profile")

    if request.method == "POST":
        form = RegistrationForm(request.POST)
        if form.is_valid():
            user = form.save()
            login(request, user)
            messages.success(request, "Welcome to ShopCore! Your account is ready.")
            return redirect("accounts:profile")
    else:
        form = RegistrationForm()

    return render(request, "accounts/register.html", {"form": form})


@login_required
def profile_view(request: HttpRequest) -> HttpResponse:
    """Display and update the logged-in user's profile and saved addresses."""
    if request.method == "POST":
        form = ProfileUpdateForm(request.POST, instance=request.user)
        if form.is_valid():
            form.save()
            messages.success(request, "Your profile has been updated.")
            return redirect("accounts:profile")
    else:
        form = ProfileUpdateForm(instance=request.user)

    addresses = request.user.addresses.all()
    return render(
        request,
        "accounts/profile.html",
        {"form": form, "addresses": addresses},
    )


@login_required
def address_create_view(request: HttpRequest) -> HttpResponse:
    """Add a new shipping address owned by the current user."""
    if request.method == "POST":
        form = AddressForm(request.POST)
        if form.is_valid():
            with transaction.atomic():
                address = form.save(commit=False)
                address.user = request.user
                # If this is the user's first address, make it default automatically.
                if not Address.objects.filter(user=request.user).exists():
                    address.is_default = True
                if address.is_default:
                    Address.objects.filter(user=request.user, is_default=True).update(
                        is_default=False
                    )
                address.save()
            messages.success(request, "Shipping address added.")
            return redirect("accounts:profile")
    else:
        form = AddressForm()

    return render(
        request,
        "accounts/address_form.html",
        {"form": form, "page_title": "Add Shipping Address"},
    )


@login_required
def address_update_view(request: HttpRequest, pk: int) -> HttpResponse:
    """Edit an existing shipping address owned by the current user.

    Filtering by user=request.user prevents IDOR attacks where a customer tries
    to modify another customer's address by guessing its primary key.
    """
    address = get_object_or_404(Address, pk=pk, user=request.user)

    if request.method == "POST":
        form = AddressForm(request.POST, instance=address)
        if form.is_valid():
            with transaction.atomic():
                updated = form.save(commit=False)
                if updated.is_default:
                    Address.objects.filter(user=request.user, is_default=True).exclude(
                        pk=address.pk
                    ).update(is_default=False)
                updated.save()
            messages.success(request, "Shipping address updated.")
            return redirect("accounts:profile")
    else:
        form = AddressForm(instance=address)

    return render(
        request,
        "accounts/address_form.html",
        {"form": form, "page_title": "Edit Shipping Address"},
    )


@login_required
@require_POST
def address_delete_view(request: HttpRequest, pk: int) -> HttpResponse:
    """Delete a shipping address owned by the current user (POST only)."""
    address = get_object_or_404(Address, pk=pk, user=request.user)
    address.delete()
    messages.success(request, "Shipping address removed.")
    return redirect("accounts:profile")


@login_required
@require_POST
def address_set_default_view(request: HttpRequest, pk: int) -> HttpResponse:
    """Set one of the current user's addresses as the default (POST only)."""
    address = get_object_or_404(Address, pk=pk, user=request.user)
    address.set_as_default()
    messages.success(request, "Default shipping address updated.")
    return redirect("accounts:profile")


@admin_required
def admin_access_check_view(request: HttpRequest) -> HttpResponse:
    """Minimal admin-only view proving role-based access control works.

    Module 7 replaces this with the full administration dashboard.
    """
    return render(request, "accounts/admin_check.html")

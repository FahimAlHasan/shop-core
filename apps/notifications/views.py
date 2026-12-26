"""Views for public contact form and admin support inbox."""

from django.contrib import messages
from django.http import HttpRequest, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from apps.accounts.permissions import admin_required
from apps.notifications.forms import ContactForm
from apps.notifications.models import ContactMessage
from apps.notifications.services import send_support_notification_email


def contact_view(request: HttpRequest) -> HttpResponse:
    """Display and process the public contact/support form."""
    initial = {}
    if request.user.is_authenticated:
        initial = {
            "name": request.user.get_full_name() or request.user.username,
            "email": request.user.email,
        }

    if request.method == "POST":
        form = ContactForm(request.POST)
        if form.is_valid():
            inquiry = form.save(commit=False)
            if request.user.is_authenticated:
                inquiry.user = request.user
            inquiry.save()
            send_support_notification_email(inquiry)
            messages.success(
                request,
                "Thank you for reaching out! Our support team has received your message.",
            )
            return redirect("notifications:contact")
    else:
        form = ContactForm(initial=initial)

    return render(request, "notifications/contact.html", {"form": form})


@admin_required
def support_inbox_view(request: HttpRequest) -> HttpResponse:
    """Admin-only inbox for reviewing and resolving customer support messages."""
    inquiries = ContactMessage.objects.select_related("user")
    filter_key = request.GET.get("status", "").strip()
    if filter_key == "open":
        inquiries = inquiries.filter(is_resolved=False)
    elif filter_key == "resolved":
        inquiries = inquiries.filter(is_resolved=True)
    else:
        filter_key = ""

    return render(
        request,
        "notifications/inbox.html",
        {"inquiries": inquiries, "filter_key": filter_key},
    )


@admin_required
@require_POST
def support_toggle_resolved_view(request: HttpRequest, pk: int) -> HttpResponse:
    """Toggle a support inquiry between open and resolved (POST only)."""
    inquiry = get_object_or_404(ContactMessage, pk=pk)
    inquiry.is_resolved = not inquiry.is_resolved
    inquiry.save(update_fields=["is_resolved"])
    state = "resolved" if inquiry.is_resolved else "reopened"
    messages.success(request, f"Support inquiry #{inquiry.pk} marked as {state}.")
    return redirect("notifications:inbox")

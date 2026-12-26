"""Email notification services for orders, low-stock alerts, and support."""

from django.conf import settings
from django.core.mail import send_mail
from django.db.models import Q
from django.template.loader import render_to_string

from apps.accounts.models import User
from apps.dashboard.services import LOW_STOCK_THRESHOLD


def _get_admin_emails() -> list[str]:
    """Return active administrator email addresses for operational alerts."""
    return list(
        User.objects.filter(is_active=True)
        .filter(Q(role=User.Role.ADMIN) | Q(is_superuser=True))
        .values_list("email", flat=True)
        .distinct()
    )


def send_order_confirmation_email(order) -> bool:
    """Send an order confirmation email to the customer.

    Always scheduled via transaction.on_commit() so rolled-back orders never
    send misleading confirmation emails.
    """
    recipient = order.user.email
    if not recipient:
        return False

    subject = f"Order Confirmed — {order.order_number}"
    body = render_to_string(
        "notifications/order_confirmation.txt",
        {"order": order, "items": order.items.all()},
    )
    send_mail(
        subject=subject,
        message=body,
        from_email=settings.DEFAULT_FROM_EMAIL,
        recipient_list=[recipient],
        fail_silently=False,
    )
    return True


def send_order_status_email(order) -> bool:
    """Notify the customer when their order status changes."""
    recipient = order.user.email
    if not recipient:
        return False

    subject = f"Order Update ({order.get_status_display()}) — {order.order_number}"
    body = render_to_string(
        "notifications/order_status_update.txt",
        {"order": order},
    )
    send_mail(
        subject=subject,
        message=body,
        from_email=settings.DEFAULT_FROM_EMAIL,
        recipient_list=[recipient],
        fail_silently=False,
    )
    return True


def send_low_stock_alert_if_needed(product) -> bool:
    """Alert store administrators when a product drops to or below threshold."""
    if product.stock > LOW_STOCK_THRESHOLD:
        return False

    admin_emails = _get_admin_emails()
    if not admin_emails:
        return False

    subject = f"Low Stock Alert: {product.name} ({product.stock} left)"
    body = render_to_string(
        "notifications/low_stock_alert.txt",
        {"product": product, "threshold": LOW_STOCK_THRESHOLD},
    )
    send_mail(
        subject=subject,
        message=body,
        from_email=settings.DEFAULT_FROM_EMAIL,
        recipient_list=admin_emails,
        fail_silently=False,
    )
    return True


def send_support_notification_email(contact_message) -> bool:
    """Notify administrators when a new contact/support message is submitted."""
    admin_emails = _get_admin_emails()
    if not admin_emails:
        return False

    subject = f"New Support Inquiry: {contact_message.subject}"
    body = render_to_string(
        "notifications/support_inquiry.txt",
        {"inquiry": contact_message},
    )
    send_mail(
        subject=subject,
        message=body,
        from_email=settings.DEFAULT_FROM_EMAIL,
        recipient_list=admin_emails,
        fail_silently=False,
    )
    return True

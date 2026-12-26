"""URL routes for contact form and admin support inbox."""

from django.urls import path

from apps.notifications import views

app_name = "notifications"

urlpatterns = [
    path("contact/", views.contact_view, name="contact"),
    path("inbox/", views.support_inbox_view, name="inbox"),
    path(
        "inbox/<int:pk>/toggle/",
        views.support_toggle_resolved_view,
        name="inbox_toggle",
    ),
]

"""Forms for submitting customer contact and support messages."""

from django import forms

from apps.notifications.models import ContactMessage


class ContactForm(forms.ModelForm):
    """Public contact/support inquiry form.

    Security: 'user' and 'is_resolved' are excluded and managed server-side.
    """

    class Meta:
        model = ContactMessage
        fields = ("name", "email", "subject", "message")
        widgets = {
            "name": forms.TextInput(attrs={"class": "form-control"}),
            "email": forms.EmailInput(attrs={"class": "form-control"}),
            "subject": forms.TextInput(attrs={"class": "form-control"}),
            "message": forms.Textarea(attrs={"class": "form-control", "rows": 5}),
        }

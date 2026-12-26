"""Forms for registration, profile updates, and shipping addresses."""

from django import forms
from django.contrib.auth.forms import AuthenticationForm, UserCreationForm

from apps.accounts.models import Address, User


def _apply_bootstrap_classes(fields: dict[str, forms.Field]) -> None:
    """Attach Bootstrap 5 form classes consistently to all form widgets."""
    for field in fields.values():
        widget = field.widget
        if isinstance(widget, forms.CheckboxInput):
            widget.attrs.setdefault("class", "form-check-input")
        else:
            widget.attrs.setdefault("class", "form-control")


class StyledAuthenticationForm(AuthenticationForm):
    """Django's built-in login form with Bootstrap styling."""

    def __init__(self, *args, **kwargs) -> None:
        super().__init__(*args, **kwargs)
        _apply_bootstrap_classes(self.fields)


class RegistrationForm(UserCreationForm):
    """Customer registration form.

    Security: 'role', 'is_staff', and 'is_superuser' are intentionally excluded
    so a user cannot escalate privileges by tampering with POST data.
    """

    email = forms.EmailField(required=True)
    first_name = forms.CharField(max_length=150, required=False)
    last_name = forms.CharField(max_length=150, required=False)

    class Meta:
        model = User
        fields = ("username", "email", "first_name", "last_name")

    def __init__(self, *args, **kwargs) -> None:
        super().__init__(*args, **kwargs)
        _apply_bootstrap_classes(self.fields)

    def clean_email(self) -> str:
        email = self.cleaned_data["email"].strip().lower()
        if User.objects.filter(email__iexact=email).exists():
            raise forms.ValidationError("An account with this email already exists.")
        return email


class ProfileUpdateForm(forms.ModelForm):
    """Allows a user to edit their own non-privileged profile details."""

    class Meta:
        model = User
        fields = ("first_name", "last_name", "email", "phone")

    def __init__(self, *args, **kwargs) -> None:
        super().__init__(*args, **kwargs)
        _apply_bootstrap_classes(self.fields)

    def clean_email(self) -> str:
        email = self.cleaned_data["email"].strip().lower()
        conflict_exists = (
            User.objects.filter(email__iexact=email)
            .exclude(pk=self.instance.pk)
            .exists()
        )
        if conflict_exists:
            raise forms.ValidationError("Another account already uses this email.")
        return email


class AddressForm(forms.ModelForm):
    """Create or update a shipping address.

    Security: 'user' is excluded and always assigned server-side from request.user.
    """

    class Meta:
        model = Address
        fields = (
            "label",
            "full_name",
            "phone",
            "street_address",
            "city",
            "state_or_division",
            "postal_code",
            "country",
            "is_default",
        )

    def __init__(self, *args, **kwargs) -> None:
        super().__init__(*args, **kwargs)
        _apply_bootstrap_classes(self.fields)

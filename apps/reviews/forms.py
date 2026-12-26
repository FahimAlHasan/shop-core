"""Forms for submitting verified product reviews."""

from django import forms

from apps.reviews.models import Review

RATING_CHOICES = [
    (5, "5 — Excellent"),
    (4, "4 — Good"),
    (3, "3 — Average"),
    (2, "2 — Fair"),
    (1, "1 — Poor"),
]


class ReviewForm(forms.ModelForm):
    """Collect rating, optional title, and comment from a verified buyer.

    Security: 'user', 'product', and 'is_approved' are excluded and assigned
    strictly on the server.
    """

    rating = forms.TypedChoiceField(
        choices=RATING_CHOICES,
        coerce=int,
        widget=forms.Select(attrs={"class": "form-select"}),
    )

    class Meta:
        model = Review
        fields = ("rating", "title", "comment")
        widgets = {
            "title": forms.TextInput(
                attrs={
                    "class": "form-control",
                    "placeholder": "Short summary (optional)",
                }
            ),
            "comment": forms.Textarea(
                attrs={
                    "class": "form-control",
                    "rows": 3,
                    "placeholder": "Share your experience with this product...",
                }
            ),
        }

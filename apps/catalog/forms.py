"""Forms for category, product, and product image CRUD."""

from decimal import Decimal

from django import forms

from apps.catalog.models import Category, Product, ProductImage


def _apply_bootstrap_classes(fields: dict[str, forms.Field]) -> None:
    """Attach Bootstrap 5 classes consistently to form widgets."""
    for field in fields.values():
        widget = field.widget
        if isinstance(widget, forms.CheckboxInput):
            widget.attrs.setdefault("class", "form-check-input")
        elif isinstance(widget, forms.Select):
            widget.attrs.setdefault("class", "form-select")
        else:
            widget.attrs.setdefault("class", "form-control")


class CategoryForm(forms.ModelForm):
    """Create or edit a catalog category."""

    class Meta:
        model = Category
        fields = ("name", "slug", "parent", "description", "is_active")

    def __init__(self, *args, **kwargs) -> None:
        super().__init__(*args, **kwargs)
        _apply_bootstrap_classes(self.fields)
        if self.instance.pk:
            # Prevent a category from selecting itself as its own parent.
            self.fields["parent"].queryset = Category.objects.exclude(
                pk=self.instance.pk
            )


class ProductForm(forms.ModelForm):
    """Create or edit a catalog product with server-side price validation."""

    class Meta:
        model = Product
        fields = (
            "category",
            "name",
            "slug",
            "sku",
            "description",
            "price",
            "stock",
            "is_active",
        )

    def __init__(self, *args, **kwargs) -> None:
        super().__init__(*args, **kwargs)
        _apply_bootstrap_classes(self.fields)

    def clean_price(self) -> Decimal:
        price = self.cleaned_data["price"]
        if price < 0:
            raise forms.ValidationError("Price cannot be negative.")
        return price


class ProductImageForm(forms.ModelForm):
    """Upload a validated image for a product."""

    class Meta:
        model = ProductImage
        fields = ("image", "alt_text", "is_primary", "display_order")

    def __init__(self, *args, **kwargs) -> None:
        super().__init__(*args, **kwargs)
        _apply_bootstrap_classes(self.fields)

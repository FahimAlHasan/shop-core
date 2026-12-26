"""File upload validators for catalog media."""

from pathlib import Path

from django.core.exceptions import ValidationError
from PIL import Image, UnidentifiedImageError

ALLOWED_IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp"}
MAX_IMAGE_SIZE_BYTES = 2 * 1024 * 1024  # 2 MB


def validate_product_image(uploaded_file) -> None:
    """Validate uploaded product image extension, size, and actual content.

    Checking only the filename extension is not enough — verifying with Pillow
    ensures disguised executables or corrupted files are rejected server-side.
    """
    ext = Path(uploaded_file.name).suffix.lower()
    if ext not in ALLOWED_IMAGE_EXTENSIONS:
        allowed = ", ".join(sorted(ALLOWED_IMAGE_EXTENSIONS))
        raise ValidationError(f"Unsupported file type. Allowed types: {allowed}.")

    if uploaded_file.size > MAX_IMAGE_SIZE_BYTES:
        raise ValidationError("Image file size must be 2 MB or smaller.")

    try:
        uploaded_file.seek(0)
        with Image.open(uploaded_file) as img:
            img.verify()
        uploaded_file.seek(0)
    except (UnidentifiedImageError, OSError) as exc:
        raise ValidationError("Uploaded file is not a valid image.") from exc

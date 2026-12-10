from io import BytesIO

from django.core.exceptions import ValidationError
from django.core.files.base import ContentFile
from PIL import Image, ImageOps, UnidentifiedImageError


THUMBNAIL_MAX_WIDTH = 1280


def shrink_image(file, max_width=THUMBNAIL_MAX_WIDTH):
    """Returns a downscaled copy if the image is wider than max_width, otherwise None."""
    file.seek(0)
    with Image.open(file) as image:
        image_format = image.format
        image = ImageOps.exif_transpose(image)
        if image.width <= max_width:
            file.seek(0)
            return None
        height = round(image.height * max_width / image.width)
        resized = image.resize((max_width, height), Image.Resampling.LANCZOS)
        if image_format == "JPEG" and resized.mode not in ("RGB", "L"):
            resized = resized.convert("RGB")
        buffer = BytesIO()
        resized.save(buffer, format=image_format, quality=85, optimize=True)
    return ContentFile(buffer.getvalue())


def validate_image_content(file):
    if getattr(file, "_committed", False):
        return
    try:
        file.seek(0)
        with Image.open(file) as image:
            image.verify()
    except (UnidentifiedImageError, OSError, SyntaxError) as error:
        raise ValidationError("The file is not a valid image.") from error
    finally:
        file.seek(0)

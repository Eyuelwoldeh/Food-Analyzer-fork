"""Read product barcodes, and prepare photos for the AI model."""

import base64
import io

import zxingcpp
from PIL import Image, ImageOps

MAX_PHOTO_SIDE = 1024  # plenty to recognise food, and keeps AI costs low


def read_barcode(photo: Image.Image) -> str | None:
    """Return the digits of the first grocery barcode in the photo, if any."""
    photo = ImageOps.exif_transpose(photo).convert("L")
    barcode = zxingcpp.read_barcode(photo, formats=zxingcpp.BarcodeFormat.EANUPC)
    # The short codes on cans (UPC-E) come back expanded to their full number.
    return barcode.text if barcode else None


def to_data_url(photo: Image.Image) -> str:
    """Shrink and re-encode the photo, which also drops location metadata."""
    photo = ImageOps.exif_transpose(photo).convert("RGB")
    photo.thumbnail((MAX_PHOTO_SIDE, MAX_PHOTO_SIDE))
    photo.info.clear()
    buffer = io.BytesIO()
    photo.save(buffer, "JPEG", quality=85)
    return "data:image/jpeg;base64," + base64.b64encode(buffer.getvalue()).decode()

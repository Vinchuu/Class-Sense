"""Validation shared by settings, exports and camera uploads."""
import re
from pathlib import Path
from io import BytesIO
from PIL import Image, ImageOps

MAX_BYTES = 20 * 1024 * 1024
MAX_PIXELS = 40_000_000


def filename_part(value):
    if (not isinstance(value, str) or not value.strip() or len(value.encode("utf-16-le")) > 180
            or value != value.strip() or value.endswith(".")
            or re.search(r'[<>:"/\\|?*\x00-\x1f]', value)
            or re.fullmatch(r"CON|PRN|AUX|NUL|COM[1-9¹²³]|LPT[1-9¹²³]", value.split(".")[0].rstrip(), re.I)):
        raise ValueError("Use a valid Windows name of up to 90 characters without reserved names or trailing dots.")
    return value


def valid_email(value):
    if not isinstance(value, str) or len(value) > 254:
        return False
    local, _, domain = value.partition("@")
    return (0 < len(local) <= 64 and not local.startswith(".") and not local.endswith(".")
            and ".." not in local and bool(re.fullmatch(r"[a-zA-Z0-9._%+'-]+", local))
            and "." in domain and all(re.fullmatch(r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?", part)
                                      for part in domain.split(".")))


def csv_safe(value):
    if isinstance(value, str) and (value.startswith(("\t", "\r", "\n")) or value.lstrip().startswith(("=", "+", "-", "@"))):
        return "'" + value
    return value


def checked_picture(raw):
    if len(raw) > MAX_BYTES:
        raise ValueError("Image exceeds 20 MiB.")
    try:
        with Image.open(BytesIO(raw)) as image:
            if image.format not in ("JPEG", "PNG", "BMP") or image.width * image.height > MAX_PIXELS:
                raise ValueError("Choose a JPEG, PNG or BMP up to 40 megapixels.")
            return ImageOps.exif_transpose(image).convert("RGB")
    except Image.DecompressionBombError as exc:
        raise ValueError("Image exceeds the pixel limit.") from exc


def load_image(path):
    import cv2
    import numpy as np
    with Path(path).open("rb") as stream:
        image = checked_picture(stream.read(MAX_BYTES + 1))
    return cv2.cvtColor(np.asarray(image), cv2.COLOR_RGB2BGR)

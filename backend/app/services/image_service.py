"""Sticker image processing: background removal for uploaded images.

Deliberately separate from caption generation (``meme_service``). No API keys
are involved here: rembg runs a real local segmentation model (U2Net, ONNX) so
the extracted subject keeps its natural silhouette with a true alpha channel.

The model file (``u2net.onnx``, ~168 MB) is downloaded automatically by rembg
on first use to ``~/.rembg/models/`` and cached for every later run.
"""

import io
import logging

from PIL import Image
from rembg import new_session, remove

logger = logging.getLogger("desimeme.image_service")

MAX_UPLOAD_BYTES = 10 * 1024 * 1024  # 10 MB
ALLOWED_FORMATS = {"JPEG", "PNG", "WEBP"}
# Sticker output never exceeds 1024px, so cap the cutout to bound payload size.
MAX_OUTPUT_SIDE = 1024


class CutoutError(Exception):
    """Safe, user-presentable failure while processing an uploaded image."""

    def __init__(self, message: str, status_code: int = 400):
        super().__init__(message)
        self.status_code = status_code


_session = None


def _get_session():
    """Load the U2Net segmentation model once per process."""
    global _session
    if _session is None:
        logger.info("Loading background-removal model (u2net)")
        _session = new_session("u2net")
    return _session


def extract_subject(data: bytes) -> bytes:
    """Remove the background of an uploaded image.

    Returns RGBA PNG bytes of the foreground subject only (alpha = 0 outside
    the subject). Raises CutoutError with a safe message on bad input.
    """
    if len(data) > MAX_UPLOAD_BYTES:
        raise CutoutError("Image is too large. Maximum size is 10 MB.", 413)
    if not data:
        raise CutoutError("No image received.", 400)

    try:
        image = Image.open(io.BytesIO(data))
        image.load()
    except Exception as exc:  # noqa: BLE001 - any decode failure = invalid file
        raise CutoutError(
            "That file is not a valid image. Use JPG, PNG or WEBP.", 400
        ) from exc

    if image.format not in ALLOWED_FORMATS:
        raise CutoutError("Unsupported image format. Use JPG, PNG or WEBP.", 415)

    # Segmentation works on opaque RGB input; transparency is produced by the mask.
    if image.mode != "RGB":
        image = image.convert("RGB")
    if max(image.size) > MAX_OUTPUT_SIDE:
        image.thumbnail((MAX_OUTPUT_SIDE, MAX_OUTPUT_SIDE), Image.LANCZOS)

    try:
        cutout = remove(image, session=_get_session(), post_process_mask=True)
    except Exception as exc:  # noqa: BLE001 - model/runtime failure
        logger.error("Background removal failed: %s", type(exc).__name__)
        raise CutoutError(
            "Background removal failed. Please try another image.", 502
        ) from exc

    if cutout.mode != "RGBA":
        cutout = cutout.convert("RGBA")

    out = io.BytesIO()
    cutout.save(out, format="PNG", optimize=True)
    logger.info("Extracted subject: %s -> %d bytes PNG", cutout.size, out.tell())
    return out.getvalue()

"""Sticker image processing: background removal for uploaded images.

Deliberately separate from caption generation (``meme_service``). No API keys
are involved here: rembg runs a real local segmentation model (U2Net family,
ONNX) so the extracted subject keeps its natural silhouette with a true alpha
channel.

The model (``u2netp``, ~4.4 MB by default - see ``Settings.cutout_model``) is
bundled with the repo under ``backend/assets/rembg/`` and loaded from there,
so no download happens at runtime (``REMBG_HOME`` points at the bundle when no
explicit value is set).

Memory notes (low-memory hosts such as Render free = 512 MB):
- rembg/onnxruntime are imported lazily, so text-only generation never pays
  the ~165 MB ML import cost.
- A process-wide lock serializes inference: two concurrent cutouts would
  roughly double peak RSS and get the worker OOM-killed.
"""

import io
import json
import logging
import os
import threading
import time
from pathlib import Path

from PIL import Image

from app.core.config import settings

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
_session_lock = threading.Lock()
# Serializes inference so concurrent uploads can't multiply peak memory.
_inference_lock = threading.Lock()

# Live progress of the most recent cutout request, exposed through /health so
# a stuck request can be located without server-log access (e.g. on Render).
# Mirrored to a file: when the process is OOM-killed the in-memory state dies
# with it, but /tmp survives a restart on the same instance.
_PROGRESS: dict[str, object] = {"stage": "idle", "ms": 0, "at": 0.0}
_PROGRESS_FILE = Path("/tmp/desimeme_cutout_progress.json")


def _mark(stage: str, t0: float) -> None:
    import resource as _resource
    import sys as _sys

    peak = _resource.getrusage(_resource.RUSAGE_SELF).ru_maxrss
    rss = round(peak / (1024 * 1024 if _sys.platform == "darwin" else 1024), 1)
    _PROGRESS.update(
        {"stage": stage, "ms": int((time.monotonic() - t0) * 1000), "at": time.time()}
    )
    logger.info("cutout stage=%s after %dms", stage, _PROGRESS["ms"])
    try:
        _PROGRESS_FILE.write_text(
            json.dumps({**_PROGRESS, "peak_rss_mb": rss, "pid": os.getpid()}),
            encoding="utf-8",
        )
    except OSError:  # never fail a cutout because of diagnostics
        pass

# Model bundled with the repo (backend/assets/rembg/models/<name>/<name>.onnx).
# Using it removes the runtime download: on some hosts (observed on Render)
# fetching from GitHub took many minutes, so the first cutout hung until the
# client gave up - and a fresh instance repeated the whole dance.
_BUNDLED_HOME = Path(__file__).resolve().parents[2] / "assets" / "rembg"


def _get_session():
    """Load the segmentation model once per process (lazy: first cutout only)."""
    global _session
    if _session is None:
        with _session_lock:
            if _session is None:
                # Imported here, not at module import: keeps boot fast and
                # text-only instances light on memory.
                from rembg import new_session

                bundled = (
                    _BUNDLED_HOME
                    / "models"
                    / settings.cutout_model
                    / f"{settings.cutout_model}.onnx"
                )
                if bundled.exists():
                    # rembg resolves models from <REMBG_HOME>/models/<name>/;
                    # point it at the bundled copy so nothing is downloaded.
                    # An explicit REMBG_HOME in the environment still wins.
                    os.environ.setdefault("REMBG_HOME", str(_BUNDLED_HOME))
                else:
                    logger.warning(
                        "Bundled model not found at %s - rembg will download it",
                        bundled,
                    )
                logger.info(
                    "Loading background-removal model (%s)", settings.cutout_model
                )
                _session = new_session(settings.cutout_model)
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
    t0 = time.monotonic()
    _PROGRESS.update({"stage": "received", "ms": 0, "at": time.time()})

    try:
        image = Image.open(io.BytesIO(data))
        image.load()
    except Exception as exc:  # noqa: BLE001 - any decode failure = invalid file
        raise CutoutError(
            "That file is not a valid image. Use JPG, PNG or WEBP.", 400
        ) from exc
    _mark("decoded", t0)

    if image.format not in ALLOWED_FORMATS:
        raise CutoutError("Unsupported image format. Use JPG, PNG or WEBP.", 415)

    # Segmentation works on opaque RGB input; transparency is produced by the mask.
    if image.mode != "RGB":
        image = image.convert("RGB")
    if max(image.size) > MAX_OUTPUT_SIDE:
        image.thumbnail((MAX_OUTPUT_SIDE, MAX_OUTPUT_SIDE), Image.LANCZOS)

    try:
        # Imported here alongside the lazy session load (see module docstring).
        # Each heavy dependency is imported separately so /health can show
        # exactly which one is slow on a constrained host.
        _mark("pre_import", t0)
        import onnxruntime  # noqa: F401  (biggest dependency, ~140 MB)

        _mark("ort_imported", t0)
        import numpy  # noqa: F401

        _mark("numpy_imported", t0)
        import scipy.ndimage  # noqa: F401

        _mark("scipy_imported", t0)
        import numba  # noqa: F401  (pymatting dependency)

        _mark("numba_imported", t0)
        import pymatting  # noqa: F401

        _mark("pymatting_imported", t0)
        from rembg import remove

        _mark("rembg_imported", t0)
        with _inference_lock:
            session = _get_session()
            _mark("session_ready", t0)
            cutout = remove(image, session=session, post_process_mask=True)
            _mark("inference_done", t0)
    except CutoutError:
        raise
    except Exception as exc:  # noqa: BLE001 - model/runtime failure
        logger.error("Background removal failed: %s", type(exc).__name__)
        raise CutoutError(
            "Background removal failed. Please try another image.", 502
        ) from exc

    if cutout.mode != "RGBA":
        cutout = cutout.convert("RGBA")

    out = io.BytesIO()
    cutout.save(out, format="PNG", optimize=True)
    _mark("saved", t0)
    logger.info("Extracted subject: %s -> %d bytes PNG", cutout.size, out.tell())
    return out.getvalue()

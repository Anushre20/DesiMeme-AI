"""Sticker image processing: background removal for uploaded images.

Deliberately separate from caption generation (``meme_service``). No API keys
are involved here: a real local segmentation model (u2net, ONNX) runs through
onnxruntime, so the extracted subject keeps its natural silhouette with a true
alpha channel.

Why onnxruntime directly instead of the ``rembg`` library: rembg imports
``pymatting`` at module level, whose ``@njit`` functions compile eagerly via
LLVM on first import (no cache in a fresh deployment). Measured: +322 MB RSS
and 17 s CPU on a fast machine - on a 0.15-CPU / 512 MB host that meant a
multi-minute import whose memory blew past the limit and got the process
OOM-killed, which surfaced as failed image uploads and instance restarts. This
module implements rembg's exact preprocessing and mask post-processing with
numpy/PIL only (~100 lines), so behaviour is preserved while staying well
inside the memory budget.

Memory notes (low-memory hosts such as Render free = 512 MB):
- onnxruntime, numpy and the model are loaded lazily on the first cutout, so
  text-only generation never pays the ~140 MB ML import cost.
- A process-wide lock serializes inference: two concurrent cutouts would
  roughly double peak RSS and get the worker OOM-killed.
- The model (``u2netp``, ~4.4 MB) is bundled under ``backend/assets/rembg/``
  so nothing is downloaded at runtime.
"""

import io
import json
import logging
import os
import threading
import time
from pathlib import Path

import numpy as np
from PIL import Image, ImageOps

from app.core.config import settings

logger = logging.getLogger("desimeme.image_service")

MAX_UPLOAD_BYTES = 10 * 1024 * 1024  # 10 MB
ALLOWED_FORMATS = {"JPEG", "PNG", "WEBP"}
# Sticker output never exceeds 1024px, so cap the cutout to bound payload size.
MAX_OUTPUT_SIDE = 1024

# u2netp preprocessing - identical to rembg's U2netpSession/BaseSession.
_INPUT_SIZE = (320, 320)
_MEAN = (0.485, 0.456, 0.406)
_STD = (0.229, 0.224, 0.225)


class CutoutError(Exception):
    """Safe, user-presentable failure while processing an uploaded image."""

    def __init__(self, message: str, status_code: int = 400):
        super().__init__(message)
        self.status_code = status_code


_session = None
_session_lock = threading.Lock()
# Serializes inference so concurrent uploads can't multiply peak memory.
_inference_lock = threading.Lock()

# Model bundled with the repo (backend/assets/rembg/models/<name>/<name>.onnx).
# Using it removes the runtime download: on some hosts (observed on Render)
# fetching from GitHub took many minutes, so the first cutout hung until the
# client gave up - and a fresh instance repeated the whole dance.
_BUNDLED_HOME = Path(__file__).resolve().parents[2] / "assets" / "rembg"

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


def _get_session():
    """Load the ONNX segmentation model once per process (lazy: first cutout)."""
    global _session
    if _session is None:
        with _session_lock:
            if _session is None:
                import onnxruntime as ort

                model_path = (
                    _BUNDLED_HOME
                    / "models"
                    / settings.cutout_model
                    / f"{settings.cutout_model}.onnx"
                )
                if not model_path.is_file():
                    logger.error("Bundled cutout model missing: %s", model_path)
                    raise CutoutError(
                        "Background removal is unavailable right now. "
                        "Please try again later.",
                        503,
                    )
                opts = ort.SessionOptions()
                # Single-threaded: the host may advertise many cores while
                # granting only a fraction of one (cgroup quota), and ORT's
                # default thread-per-core pool would thrash and waste memory.
                opts.intra_op_num_threads = 1
                opts.inter_op_num_threads = 1
                # Measured: with the memory pattern enabled, ORT's SECOND
                # inference allocates a ~180 MB persistent pattern buffer
                # (run peaks: 265 -> 461 MB locally; on a 512 MB host that
                # crosses the limit and gets the process OOM-killed). Without
                # it peaks stay ~285 MB and flat across runs.
                opts.enable_mem_pattern = False
                logger.info(
                    "Loading background-removal model (%s)", settings.cutout_model
                )
                _session = ort.InferenceSession(
                    str(model_path),
                    sess_options=opts,
                    providers=["CPUExecutionProvider"],
                )
    return _session


def _normalize(image: Image.Image) -> np.ndarray:
    """rembg's BaseSession.normalize, replicated exactly (LUT form)."""
    im = image.convert("RGB").resize(_INPUT_SIZE, Image.Resampling.LANCZOS)
    pixels = np.asarray(im)
    # Each RGB channel has only 256 possible values after resizing.
    levels = np.arange(256, dtype=np.float64) / max(pixels.max(), 1e-6)
    tensor = np.empty((1, 3, im.height, im.width), dtype=np.float32)
    for c in range(3):
        lookup = ((levels - _MEAN[c]) / _STD[c]).astype(np.float32)
        tensor[0, c] = lookup[pixels[:, :, c]]
    return tensor


def _predict_mask(session, image: Image.Image) -> Image.Image:
    """Run u2netp and return its mask at the image's size (rembg parity)."""
    input_name = session.get_inputs()[0].name
    outs = session.run(None, {input_name: _normalize(image)})
    pred = outs[0][:, 0, :, :]  # (1, 320, 320)
    hi, lo = float(pred.max()), float(pred.min())
    pred = (pred - lo) / (hi - lo + 1e-8)  # guard solid-colour degenerate case
    mask = Image.fromarray((np.squeeze(pred) * 255).astype("uint8"), mode="L")
    return mask.resize(image.size, Image.Resampling.LANCZOS)


def _cross_open(mask: np.ndarray) -> np.ndarray:
    """Grey-opening with the 3x3 cross footprint (scipy parity, numpy only)."""
    m = mask.astype(np.int16)
    p = np.pad(m, 1, mode="reflect")
    c = p[1:-1, 1:-1]
    eroded = np.minimum.reduce(
        [c, p[:-2, 1:-1], p[2:, 1:-1], p[1:-1, :-2], p[1:-1, 2:]]
    )
    q = np.pad(eroded, 1, mode="reflect")
    d = q[1:-1, 1:-1]
    return np.maximum.reduce(
        [d, q[:-2, 1:-1], q[2:, 1:-1], q[1:-1, :-2], q[1:-1, 2:]]
    ).astype(np.uint8)


def _gaussian(mask: np.ndarray, sigma: float = 2.0) -> np.ndarray:
    """Separable Gaussian blur matching scipy.ndimage.gaussian_filter defaults."""
    radius = int(4.0 * sigma + 0.5)  # truncate=4.0, as scipy uses
    x = np.arange(-radius, radius + 1, dtype=np.float64)
    weights = np.exp(-0.5 * (x / sigma) ** 2)
    weights /= weights.sum()
    row = mask.astype(np.float64)
    p = np.pad(row, ((0, 0), (radius, radius)), mode="reflect")
    tmp = np.zeros_like(row)
    for i, w in enumerate(weights):
        tmp += w * p[:, i : i + row.shape[1]]
    p = np.pad(tmp, ((radius, radius), (0, 0)), mode="reflect")
    out = np.zeros_like(tmp)
    for i, w in enumerate(weights):
        out += w * p[i : i + tmp.shape[0], :]
    return out


def _post_process(mask: np.ndarray) -> np.ndarray:
    """rembg's post_process: smooth boundary, then binarize (numpy only)."""
    mask = _cross_open(mask)
    mask = _gaussian(mask.astype(np.float64), sigma=2.0)
    return np.where(mask < 127, 0, 255).astype(np.uint8)


def _naive_cutout(image: Image.Image, mask: Image.Image) -> Image.Image:
    """rembg's naive_cutout: composite the subject over transparency."""
    empty = Image.new("RGBA", image.size, 0)
    return Image.composite(image, empty, mask)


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

    if image.format not in ALLOWED_FORMATS:
        raise CutoutError("Unsupported image format. Use JPG, PNG or WEBP.", 415)
    _mark("decoded", t0)

    # Honour EXIF orientation (rembg's remove() did this internally).
    transposed = ImageOps.exif_transpose(image)
    if transposed is not None:
        image = transposed

    # Segmentation works on opaque RGB input; transparency is produced by the mask.
    if image.mode != "RGB":
        image = image.convert("RGB")
    if max(image.size) > MAX_OUTPUT_SIDE:
        image.thumbnail((MAX_OUTPUT_SIDE, MAX_OUTPUT_SIDE), Image.LANCZOS)

    try:
        with _inference_lock:
            _mark("session_loading", t0)
            session = _get_session()
            _mark("session_ready", t0)
            mask = _predict_mask(session, image)
            _mark("inference_done", t0)
            mask = Image.fromarray(_post_process(np.asarray(mask)))
            cutout = _naive_cutout(image, mask)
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

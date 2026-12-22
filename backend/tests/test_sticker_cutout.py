"""Tests for POST /api/sticker/cutout (background removal)."""

import io

import pytest
from PIL import Image
from fastapi.testclient import TestClient

from app.main import app
from app.routes import sticker as sticker_route
from app.services import image_service

client = TestClient(app)


def _png_bytes(size=(64, 64), color=(200, 40, 40)) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", size, color).save(buf, format="PNG")
    return buf.getvalue()


def test_cutout_requires_a_file():
    response = client.post("/api/sticker/cutout")
    assert response.status_code == 422


def test_cutout_rejects_non_image(monkeypatch):
    response = client.post(
        "/api/sticker/cutout",
        files={"file": ("evil.exe", b"not an image at all", "application/octet-stream")},
    )
    assert response.status_code == 400
    assert "not a valid image" in response.json()["detail"]


def test_cutout_rejects_oversized_upload(monkeypatch):
    monkeypatch.setattr(image_service, "MAX_UPLOAD_BYTES", 100)
    response = client.post(
        "/api/sticker/cutout",
        files={"file": ("big.png", _png_bytes((64, 64)), "image/png")},
    )
    assert response.status_code == 413
    assert "10 MB" in response.json()["detail"]


def test_cutout_returns_rgba_png_with_transparency(monkeypatch):
    """Real segmentation path: input JPEG in -> RGBA PNG (alpha) out."""
    # Use a small solid-color image so the real U2Net session runs quickly.
    buf = io.BytesIO()
    Image.new("RGB", (96, 96), (30, 120, 220)).save(buf, format="JPEG")
    response = client.post(
        "/api/sticker/cutout",
        files={"file": ("photo.jpg", buf.getvalue(), "image/jpeg")},
    )
    assert response.status_code == 200
    assert response.headers["content-type"] == "image/png"
    body = response.content
    assert body[:8] == b"\x89PNG\r\n\x1a\n"  # genuinely a PNG, not renamed bytes
    # color type at byte 25 of a PNG header: 6 = RGBA (alpha channel present)
    assert body[25] == 6
    out = Image.open(io.BytesIO(body))
    assert out.mode == "RGBA"


def test_cutout_error_maps_to_safe_message(monkeypatch):
    def boom(_data):
        raise image_service.CutoutError("Background removal failed. Please try another image.", 502)

    monkeypatch.setattr("app.routes.sticker.extract_subject", boom)
    response = client.post(
        "/api/sticker/cutout",
        files={"file": ("photo.jpg", _png_bytes(), "image/png")},
    )
    assert response.status_code == 502
    detail = response.json()["detail"]
    assert "Background removal failed" in detail
    assert "Traceback" not in detail


def test_cutout_is_separate_from_caption_service():
    """Image processing must not leak into the Gemini caption service."""
    assert not hasattr(image_service, "generate_content")
    assert "image_service" not in dir(__import__("app.services.meme_service", fromlist=["x"]))


def test_bundled_model_ships_with_repo():
    """The default cutout model must be bundled - no runtime GitHub download.

    On Render the download from GitHub took minutes (or never finished), so
    the first cutout request hung until the client gave up.
    """
    from app.core.config import settings

    bundled = (
        image_service._BUNDLED_HOME
        / "models"
        / settings.cutout_model
        / f"{settings.cutout_model}.onnx"
    )
    assert bundled.is_file(), f"missing bundled model: {bundled}"
    assert bundled.stat().st_size > 1_000_000, "bundled model looks truncated"


def test_bundled_u2netp_matches_rembg_checksum():
    """Guard against a corrupted/replaced asset (rembg's known md5)."""
    import hashlib

    from app.core.config import settings

    if settings.cutout_model != "u2netp":
        pytest.skip("checksum known only for u2netp")
    path = (
        image_service._BUNDLED_HOME / "models" / "u2netp" / "u2netp.onnx"
    )
    digest = hashlib.md5(path.read_bytes()).hexdigest()
    assert digest == "8e83ca70e441ab06c318d82300c84806"

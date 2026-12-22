"""CORS preflight + generation-through-CORS tests.

Run from backend/: .venv/bin/python -m pytest tests -q

Regression cover for the "OPTIONS /api/generate -> 400 Bad Request" bug:
Vite had drifted to port 5174 (5173 busy), the origin was not allow-listed,
and Starlette answered the preflight with 400 "Disallowed CORS origin".
"""

from unittest.mock import patch

from fastapi.testclient import TestClient

from app.main import app
from app.services import meme_service

client = TestClient(app)

CAPTIONS = [
    "POV: chai ke bina meeting start hona ek crime hai",
    "Meri productivity sirf deadline se do ghante pehle jaagti hai",
    "Boss bol raha hai team player main sirf spectator hu",
    "Monday morning ka mood jaise battery 1% par ho",
    "Ek aur email aaya toh laptop ko ghazi banadungi",
]


def _preflight(origin: str, request_headers: str = "content-type"):
    return client.options(
        "/api/generate",
        headers={
            "Origin": origin,
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": request_headers,
        },
    )


def test_health_still_ok():
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_preflight_from_configured_frontend_origin_ok():
    response = _preflight("http://localhost:5173")
    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == "http://localhost:5173"
    assert "POST" in response.headers["access-control-allow-methods"]
    assert "content-type" in response.headers["access-control-allow-headers"]


def test_preflight_from_production_vercel_origin_ok():
    """The deployed Vercel frontend must be able to preflight (Issue: 400)."""
    origin = "https://desimemeai.vercel.app"
    response = _preflight(origin)
    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == origin
    assert "POST" in response.headers["access-control-allow-methods"]
    assert "content-type" in response.headers["access-control-allow-headers"]


def test_simple_response_carries_vercel_origin():
    """Non-preflight responses must echo the Vercel origin too."""
    response = client.get("/health", headers={"Origin": "https://desimemeai.vercel.app"})
    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == "https://desimemeai.vercel.app"


def test_preflight_from_drifted_vite_port_ok():
    """The original bug: Vite moved to 5174 because 5173 was busy."""
    response = _preflight("http://localhost:5174")
    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == "http://localhost:5174"


def test_preflight_accepts_all_local_host_spellings_and_any_port():
    for origin in (
        "http://127.0.0.1:5173",
        "http://127.0.0.1:5174",
        "http://[::1]:5174",
        "http://localhost:9999",
    ):
        response = _preflight(origin)
        assert response.status_code == 200, origin
        assert response.headers["access-control-allow-origin"] == origin


def test_preflight_allows_content_type_and_authorization_headers():
    response = _preflight(
        "http://localhost:5174",
        request_headers="content-type, authorization",
    )
    assert response.status_code == 200
    allowed = response.headers["access-control-allow-headers"].lower()
    assert "content-type" in allowed
    assert "authorization" in allowed


def test_preflight_rejects_non_local_origin():
    """Localhost-only regex: foreign origins must NOT be allowed."""
    response = _preflight("https://evil.example")
    assert response.status_code == 400
    assert "origin" in response.text.lower()


def test_post_generate_executes_with_cors_origin_header(monkeypatch):
    """The actual POST (after a successful preflight) still returns captions."""
    monkeypatch.setattr(meme_service.settings, "ai_api_key", "test-key")

    with patch.object(meme_service, "_call_gemini", return_value=(list(CAPTIONS), None)):
        response = client.post(
            "/api/generate",
            json={"text": "Monday mood", "mode": "meme"},
            headers={"Origin": "http://localhost:5174"},
        )

    assert response.status_code == 200
    body = response.json()
    assert body["mode"] == "meme"
    assert body["captions"] == CAPTIONS
    # simple (non-preflight) responses must echo the allowed origin too
    assert response.headers["access-control-allow-origin"] == "http://localhost:5174"


def test_post_generate_sticker_mode_with_cors_origin(monkeypatch):
    monkeypatch.setattr(meme_service.settings, "ai_api_key", "test-key")
    sticker = meme_service.StickerInfo(text="Chai dedo bhai", emoji="☕")

    with patch.object(meme_service, "_call_gemini", return_value=(list(CAPTIONS), sticker)):
        response = client.post(
            "/api/generate",
            json={"text": "boss ne meeting daal di", "mode": "sticker"},
            headers={"Origin": "http://localhost:5173"},
        )

    assert response.status_code == 200
    body = response.json()
    assert len(body["captions"]) == 5
    assert body["sticker"]["emoji"] == "☕"
    assert response.headers["access-control-allow-origin"] == "http://localhost:5173"


def test_health_reports_memory_fields():
    """Additive RSS diagnostics for watching headroom on 512 MB hosts."""
    response = client.get("/health")
    body = response.json()
    assert body["status"] == "ok"  # original contract intact
    assert body["message"] == "DesiMeme AI backend is running"
    assert body["peak_rss_mb"] and body["peak_rss_mb"] > 0

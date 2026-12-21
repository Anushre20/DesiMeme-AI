"""Tests for POST /api/generate (Gemini-backed caption generation).

Run from backend/: .venv/bin/python -m pytest tests -q
The Gemini SDK call is mocked, so no API key or network access is needed.
"""

from unittest.mock import patch

from fastapi.testclient import TestClient
from google.genai import errors as genai_errors

from app.main import app
from app.services import meme_service

client = TestClient(app)

AI_CAPTIONS = [
    "POV: Sunday raat ko hi Monday ka trauma shuru ho gaya 🫠",
    "Me justifying my third chai like it's a personality trait",
    "My confidence and my bank balance - both in free fall",
    "Dramatic me declaring war over one missed call from my crush",
    "Alarm bajta hai, mai emotionally resign kar leti hu",
]


def test_generate_returns_five_ai_captions(monkeypatch):
    monkeypatch.setattr(meme_service.settings, "ai_api_key", "test-key")

    with patch.object(meme_service, "_call_gemini", return_value=(list(AI_CAPTIONS), None)) as fake:
        response = client.post("/api/generate", json={"text": "Monday mood", "mode": "meme"})

    assert response.status_code == 200
    body = response.json()
    assert body["mode"] == "meme"
    assert len(body["captions"]) == 5
    assert body["captions"] == AI_CAPTIONS
    assert body["image_url"] is None
    assert body["sticker"] is None  # meme mode carries no sticker payload
    assert isinstance(body["message"], str)
    # the user's situation reaches the prompt, and the key never reaches the client
    assert "Monday mood" in fake.call_args.args[0]
    assert fake.call_args.args[1] == "meme"
    assert "test-key" not in response.text


def test_generate_missing_api_key_returns_clear_config_error(monkeypatch):
    monkeypatch.setattr(meme_service.settings, "ai_api_key", "")

    response = client.post("/api/generate", json={"text": "hi", "mode": "meme"})

    assert response.status_code == 503
    assert "AI_API_KEY" in response.json()["detail"]


def test_generate_gemini_failure_returns_safe_error(monkeypatch):
    monkeypatch.setattr(meme_service.settings, "ai_api_key", "test-key")
    monkeypatch.setattr(meme_service.time, "sleep", lambda _s: None)

    with patch.object(meme_service, "_call_gemini", side_effect=RuntimeError("boom")) as fake:
        response = client.post("/api/generate", json={"text": "hi", "mode": "meme"})

    assert response.status_code == 502
    detail = response.json()["detail"]
    assert "boom" not in detail  # raw upstream errors are not leaked
    assert "Traceback" not in response.text
    assert fake.call_count == meme_service.MAX_ATTEMPTS  # bounded, never infinite


def test_generate_never_falls_back_to_fake_captions(monkeypatch):
    monkeypatch.setattr(meme_service.settings, "ai_api_key", "test-key")
    monkeypatch.setattr(meme_service.time, "sleep", lambda _s: None)

    with patch.object(meme_service, "_call_gemini", return_value=([], None)):
        response = client.post("/api/generate", json={"text": "hi", "mode": "meme"})

    assert response.status_code == 502
    assert "captions" not in response.json()  # error payloads carry no fake captions


def test_generate_quota_error_is_not_retried_and_is_explained(monkeypatch):
    monkeypatch.setattr(meme_service.settings, "ai_api_key", "test-key")
    quota_error = genai_errors.ClientError(
        429, {"error": {"code": 429, "message": "quota", "status": "RESOURCE_EXHAUSTED"}}
    )

    with patch.object(meme_service, "_call_gemini", side_effect=quota_error) as fake:
        response = client.post("/api/generate", json={"text": "hi", "mode": "meme"})

    assert response.status_code == 503
    assert "limit" in response.json()["detail"].lower()
    assert fake.call_count == 1  # quota errors must not burn more requests


def test_retry_backoff_is_exponential_and_bounded(monkeypatch):
    monkeypatch.setattr(meme_service.settings, "ai_api_key", "test-key")
    sleeps: list[float] = []
    monkeypatch.setattr(meme_service.time, "sleep", sleeps.append)

    with patch.object(meme_service, "_call_gemini", side_effect=RuntimeError("503 UNAVAILABLE")) as fake:
        response = client.post("/api/generate", json={"text": "hi", "mode": "meme"})

    assert response.status_code == 502
    # finite number of retries: MAX_ATTEMPTS - 1 sleeps, never a loop forever
    assert len(sleeps) == meme_service.MAX_ATTEMPTS - 1
    # each successive delay doubles (exponential backoff)
    assert sleeps == [meme_service.BACKOFF_SECONDS * (2 ** i) for i in range(len(sleeps))]


def test_sticker_mode_returns_sticker_info(monkeypatch):
    monkeypatch.setattr(meme_service.settings, "ai_api_key", "test-key")
    sticker = meme_service.StickerInfo(text="Chai peene do bhai", emoji="☕")

    with patch.object(meme_service, "_call_gemini", return_value=(list(AI_CAPTIONS), sticker)) as fake:
        response = client.post(
            "/api/generate", json={"text": "boss ne 8 baje meeting daal di", "mode": "sticker"}
        )

    assert response.status_code == 200
    body = response.json()
    assert body["mode"] == "sticker"
    assert body["sticker"] == {"text": "Chai peene do bhai", "emoji": "☕"}
    assert len(body["captions"]) == 5  # existing caption flow still works in sticker mode
    assert fake.call_args.args[1] == "sticker"
    assert '"sticker"' in fake.call_args.args[0]  # prompt asks Gemini for the sticker object


def test_sticker_helpers_sanitize_text_and_emoji():
    cleaned = meme_service._clean_sticker({"text": '1. "Chai time"', "emoji": "ha ha 😂"})
    assert cleaned is not None
    assert cleaned.text == "Chai time"
    assert cleaned.emoji == "😂"
    assert meme_service._clean_sticker({"text": "   ", "emoji": "x"}) is None
    assert meme_service._clean_sticker("not a dict") is None


def test_strip_noise_removes_numbering_and_quotes():
    raw = ['1. "Pov first"', "2) Second one", "- Third"]
    assert [meme_service._strip_noise(c) for c in raw] == ["Pov first", "Second one", "Third"]

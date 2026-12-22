"""Tests for the "Generate 5 More" flow: exclude_captions + novelty filtering.

Run from backend/: .venv/bin/python -m pytest tests -q
The Gemini SDK call is mocked, so no API key or network access is needed.
"""

from unittest.mock import patch

from fastapi.testclient import TestClient

from app.main import app
from app.services import meme_service

client = TestClient(app)

OLD_BATCH = [
    "POV: Monday meeting before chai is an extreme sport",
    "Me surviving a Monday meeting without my first cup of chai",
    "Who decided quarterly targets before chai should be legal",
    "I am present in this room but spiritually I have resigned",
    "Bhai pehle chai laao warna main boss ko bol dunga",
]

NEW_BATCH = [
    "My soul left the body when the alarm went off for office",
    "Chai ka withdrawal symptoms dikh rahe hain mujhe aaj",
    "Boss ne bola weekend pe kaam karlo maine bol diya nahi",
    "Salary credit hote hi wallet ne aankhen band kar li",
    "Traffic mein 2 ghante phase kar motivation gaya gaya",
]


def _post(payload: dict):
    return client.post("/api/generate", json=payload)


def test_request_without_exclude_captions_still_works(monkeypatch):
    """Backward compatibility: old requests (no exclude field) are unchanged."""
    monkeypatch.setattr(meme_service.settings, "ai_api_key", "test-key")

    with patch.object(meme_service, "_call_gemini", return_value=(list(OLD_BATCH), None)) as fake:
        response = _post({"text": "Monday mood", "mode": "meme"})

    assert response.status_code == 200
    body = response.json()
    assert len(body["captions"]) == 5
    assert body["captions"] == OLD_BATCH
    # prompt has no novelty section when nothing is excluded
    assert "OFF LIMITS" not in fake.call_args.args[0]


def test_exclude_captions_reaches_prompt_and_are_excluded(monkeypatch):
    monkeypatch.setattr(meme_service.settings, "ai_api_key", "test-key")
    monkeypatch.setattr(meme_service.time, "sleep", lambda _s: None)

    def fake_gemini(prompt: str, mode: str, timeout_ms: int = 0):
        # first attempt returns a mix: one repeat (reworded), four fresh ones
        return (
            [
                "POV: Monday meeting before chai is an extreme sport",  # exact repeat
                *NEW_BATCH[:4],
            ],
            None,
        )

    with patch.object(meme_service, "_call_gemini", side_effect=fake_gemini) as fake:
        response = _post(
            {"text": "Monday mood", "mode": "meme", "exclude_captions": OLD_BATCH}
        )

    assert response.status_code == 200
    body = response.json()
    # the excluded caption never comes back
    assert "POV: Monday meeting before chai is an extreme sport" not in body["captions"]
    assert len(body["captions"]) == 4  # one slot was consumed by filtering, no padding
    # the prompt lists every excluded caption and the freshness rules
    prompt = fake.call_args.args[0]
    assert "OFF LIMITS" in prompt
    for caption in OLD_BATCH:
        assert caption in prompt


def test_minor_rewrites_of_excluded_captions_are_rejected(monkeypatch):
    """Word-order/case/punctuation changes of an excluded line must be dropped."""
    monkeypatch.setattr(meme_service.settings, "ai_api_key", "test-key")
    monkeypatch.setattr(meme_service.time, "sleep", lambda _s: None)

    with patch.object(meme_service, "_call_gemini", return_value=(list(NEW_BATCH), None)) as fake:
        response = _post(
            {
                "text": "Monday mood",
                "mode": "meme",
                "exclude_captions": [
                    "My soul left the body when the alarm went off for office",  # NEW_BATCH[0]
                    "chAI ka WITHDRAWal symptoms dikh rahe hain mujhe aaj!",  # NEW_BATCH[1] reworded case/punct
                ],
            }
        )

    assert response.status_code == 200
    captions = response.json()["captions"]
    assert len(captions) == 3  # two rejected (one exact, one normalized), never padded back
    joined = " ".join(captions).casefold()
    assert "soul left the body" not in joined
    assert "withdrawal" not in joined
    assert fake.call_count >= 1


def test_retry_uses_stronger_novelty_instruction(monkeypatch):
    """When a batch is mostly duplicates, the next attempt demands stronger novelty."""
    monkeypatch.setattr(meme_service.settings, "ai_api_key", "test-key")
    monkeypatch.setattr(meme_service.time, "sleep", lambda _s: None)

    calls: list[str] = []

    def fake_gemini(prompt: str, mode: str, timeout_ms: int = 0):
        calls.append(prompt)
        if len(calls) == 1:
            return (list(OLD_BATCH), None)  # first attempt: all duplicates
        return (list(NEW_BATCH), None)  # second attempt: all fresh

    with patch.object(meme_service, "_call_gemini", side_effect=fake_gemini):
        response = _post(
            {"text": "Monday mood", "mode": "meme", "exclude_captions": OLD_BATCH}
        )

    assert response.status_code == 200
    assert len(calls) == 2  # retried because attempt 1 produced nothing fresh
    assert "genuinely different joke" in calls[1]  # stronger novelty wording
    assert "genuinely different joke" not in calls[0]
    # none of the excluded captions leak into the response
    response_captions = response.json()["captions"]
    assert not set(response_captions) & set(OLD_BATCH)


def test_repeated_batches_never_return_same_captions(monkeypatch):
    """Simulates two consecutive batches: second response filtered against first."""
    monkeypatch.setattr(meme_service.settings, "ai_api_key", "test-key")
    monkeypatch.setattr(meme_service.time, "sleep", lambda _s: None)

    with patch.object(meme_service, "_call_gemini", return_value=(list(OLD_BATCH), None)):
        first = _post({"text": "Monday mood", "mode": "meme"})
    assert first.status_code == 200
    batch_one = first.json()["captions"]

    # Gemini misbehaves and echoes batch one back plus one fresh caption
    with patch.object(
        meme_service,
        "_call_gemini",
        return_value=([*batch_one, NEW_BATCH[0]], None),
    ):
        second = _post(
            {"text": "Monday mood", "mode": "meme", "exclude_captions": batch_one}
        )

    assert second.status_code == 200
    batch_two = second.json()["captions"]
    assert batch_two == [NEW_BATCH[0]]  # echoes dropped, fresh kept, no padding
    assert not set(batch_two) & set(batch_one)


def test_too_similar_helper_normalizes_case_punctuation_and_spacing():
    seen_norm = meme_service._normalize("Chai time nahi, crisis time!")
    seen = [(seen_norm, frozenset(seen_norm.split()))]
    assert meme_service._too_similar("  chai time nahi, crisis time  ", seen)
    assert meme_service._too_similar("CHAI TIME nahi... crisis time??", seen)
    assert not meme_service._too_similar("Alarm bajta hai mai resign kar leti hu", seen)
    assert meme_service._too_similar("   ", seen)  # empty captions are never "new"


def test_sticker_mode_with_exclusions_still_returns_sticker(monkeypatch):
    monkeypatch.setattr(meme_service.settings, "ai_api_key", "test-key")
    sticker = meme_service.StickerInfo(text="Naya drama", emoji="🎭")

    with patch.object(meme_service, "_call_gemini", return_value=(list(NEW_BATCH), sticker)) as fake:
        response = _post(
            {
                "text": "Monday mood",
                "mode": "sticker",
                "exclude_captions": OLD_BATCH,
            }
        )

    assert response.status_code == 200
    body = response.json()
    assert body["sticker"] == {"text": "Naya drama", "emoji": "🎭"}
    assert len(body["captions"]) == 5
    assert "OFF LIMITS" in fake.call_args.args[0]


def test_exclude_field_is_optional_and_defaults_empty():
    assert meme_service.GenerateRequest(text="hi").exclude_captions == []
    assert meme_service.GenerateRequest(
        text="hi", mode="sticker", exclude_captions=["a"]
    ).exclude_captions == ["a"]


def test_service_caps_exclusions_sent_to_the_prompt(monkeypatch):
    monkeypatch.setattr(meme_service.settings, "ai_api_key", "test-key")

    with patch.object(meme_service, "_call_gemini", return_value=(list(NEW_BATCH), None)) as fake:
        response = _post(
            {
                "text": "Monday mood",
                "mode": "meme",
                "exclude_captions": [f"old punchline number {i}" for i in range(300)],
            }
        )

    assert response.status_code == 200
    prompt = fake.call_args.args[0]
    assert "old punchline number 199" in prompt  # within the 200 cap
    assert "old punchline number 250" not in prompt  # beyond it
    assert "old punchline number 250" not in " ".join(response.json()["captions"])

"""Total-deadline budget tests for the Gemini generation loop.

The backend must never retry beyond TOTAL_DEADLINE_SECONDS: the frontend
aborts at 75s, so a bounded backend guarantees the client always gets a JSON
error instead of hanging (Issue: very long loading, then generic failure).

Run from backend/: .venv/bin/python -m pytest tests -q
"""

from unittest.mock import patch

from fastapi.testclient import TestClient

from app.main import app
from app.services import meme_service

client = TestClient(app)

BATCH = [
    "POV: Monday mood ka full package",
    "Chai bhi late, boss bhi late",
    "Ek aur meeting toh ab bas",
    "Deadline aaj hi kyun aati hai",
    "Main bas scroll kar raha hu",
]


def test_call_gemini_receives_bounded_timeout(monkeypatch):
    """Each attempt's timeout must be clamped to the request budget."""
    monkeypatch.setattr(meme_service.settings, "ai_api_key", "test-key")

    with patch.object(
        meme_service, "_call_gemini", return_value=(list(BATCH), None)
    ) as fake:
        response = client.post("/api/generate", json={"text": "hi", "mode": "meme"})

    assert response.status_code == 200
    timeout_ms = fake.call_args.kwargs.get("timeout_ms")
    assert timeout_ms is not None
    assert 0 < timeout_ms <= meme_service.REQUEST_TIMEOUT_MS


def test_deadline_stops_retries(monkeypatch):
    """Once the wall-clock budget is spent, no further Gemini calls are made."""
    monkeypatch.setattr(meme_service.settings, "ai_api_key", "test-key")
    monkeypatch.setattr(meme_service.time, "sleep", lambda _s: None)

    clock = {"t": 0.0}

    def fake_monotonic():
        return clock["t"]

    calls = {"n": 0}

    def fake_gemini(prompt, mode, timeout_ms=0):
        calls["n"] += 1
        clock["t"] += 45  # blow the whole 40s budget on the first attempt
        return ([], None)

    with patch.object(meme_service.time, "monotonic", side_effect=fake_monotonic), \
         patch.object(meme_service, "_call_gemini", side_effect=fake_gemini):
        response = client.post("/api/generate", json={"text": "hi", "mode": "meme"})

    assert calls["n"] == 1  # deadline hit -> loop broke, no second attempt
    assert response.status_code == 502  # no captions -> safe error, not a hang


def test_per_attempt_timeout_never_exceeds_remaining_budget(monkeypatch):
    """The timeout handed to Gemini shrinks as the budget is consumed."""
    monkeypatch.setattr(meme_service.settings, "ai_api_key", "test-key")
    monkeypatch.setattr(meme_service.time, "sleep", lambda _s: None)

    clock = {"t": 0.0}
    seen_timeouts: list[int] = []

    def fake_gemini(prompt, mode, timeout_ms=0):
        seen_timeouts.append(timeout_ms)
        if len(seen_timeouts) == 1:
            clock["t"] += 30  # eat most of the 40s budget
            return ([], None)  # force a retry
        return (list(BATCH), None)

    with patch.object(meme_service.time, "monotonic", side_effect=lambda: clock["t"]), \
         patch.object(meme_service, "_call_gemini", side_effect=fake_gemini):
        response = client.post("/api/generate", json={"text": "hi", "mode": "meme"})

    assert response.status_code == 200
    assert len(seen_timeouts) == 2
    assert seen_timeouts[1] < seen_timeouts[0]  # second call got the remainder
    assert seen_timeouts[1] <= 15_000  # ~10s left of the 40s budget

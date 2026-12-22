"""AI meme caption generation powered by Gemini via the official google-genai SDK."""

import json
import logging
import re
import time

from fastapi import HTTPException
from google import genai
from google.genai import errors as genai_errors
from google.genai import types
from pydantic import BaseModel, Field

from app.core.config import settings
from app.schemas.meme import GenerateRequest, GenerateResponse, StickerInfo

logger = logging.getLogger("desimeme.meme_service")

CAPTION_COUNT = 5
MAX_ATTEMPTS = 3
BACKOFF_SECONDS = 2
# Per-attempt Gemini timeout. Flash-lite normally answers in 2-8s; 20s is a
# generous ceiling - waiting longer never rescued a request in practice.
REQUEST_TIMEOUT_MS = 20_000
# Hard wall-clock budget for the whole request (all attempts + backoff).
# Kept below the frontend's 60s abort so the client always receives a real
# JSON error instead of a network timeout.
TOTAL_DEADLINE_SECONDS = 40

# Strips leading numbering/bullets ("1.", "2)", "-") that models sometimes add.
_NUMBERED_PREFIX = re.compile(r"^\s*(?:[-•*]\s*)*(?:\d{1,2}[.)]|[-•*])\s*")
_FENCE = re.compile(r"^```[a-zA-Z]*\s*|\s*```$")
_QUOTES = "\"'“”‘’«»"


class GenerationError(Exception):
    """Gemini answered, but the response had no usable captions."""


class _CaptionList(BaseModel):
    """JSON shape requested from Gemini through response_schema."""

    captions: list[str] = Field(description=f"Exactly {CAPTION_COUNT} short meme captions")


class _GeminiSticker(BaseModel):
    text: str = Field(description="Punchy sticker phrase, at most 6 words, no quotes or numbering")
    emoji: str = Field(description="A single emoji showing the expression")


class _StickerPayload(BaseModel):
    """JSON shape requested from Gemini for sticker mode."""

    captions: list[str] = Field(description=f"Exactly {CAPTION_COUNT} short meme captions")
    sticker: _GeminiSticker = Field(description="Sticker phrase and expression for this situation")


def _build_prompt(
    text: str,
    mode: str,
    exclude: list[str] | None = None,
    *,
    stronger: bool = False,
) -> str:
    """Prompt for a creative Indian meme writer; five distinct formats required.

    ``exclude`` carries punchlines already generated for this prompt (earlier
    batches). ``stronger`` tightens the novelty wording on retry attempts when
    the model kept returning near-duplicates.
    """
    exclude = [c for c in (exclude or []) if c.strip()]
    sticker_rule = ""
    json_example = '{"captions": ["...", "...", "...", "...", "..."]}'
    if mode == "sticker":
        sticker_rule = (
            '- Also return a "sticker" object for a die-cut sticker of this situation: '
            '"text" is a punchy phrase of at most 6 words capturing the vibe (no quotes or '
            'numbering), and "emoji" is a single emoji showing the expression.\n'
        )
        json_example = (
            '{"captions": ["...", "...", "...", "...", "..."], '
            '"sticker": {"text": "punchy phrase", "emoji": "😂"}}'
        )

    styles_rule = (
        "- Use five distinct styles, one per caption: (1) POV opener, (2) relatable reaction, "
        "(3) sarcastic one-liner, (4) dramatic exaggeration, (5) conversational humour."
    )
    novelty_block = ""
    if exclude:
        listed = "\n".join(f"{i}. {c}" for i, c in enumerate(exclude, 1))
        retry_rule = (
            "- Do not rephrase, lightly edit or swap words in any excluded caption - "
            "every single line must be a genuinely different joke.\n"
            if stronger
            else ""
        )
        styles_rule = (
            "- Vary the humour style across captions (POV, reaction, sarcasm, dramatic "
            "exaggeration, wordplay, conversational humour) - but never copy the shape "
            "of an excluded line."
        )
        novelty_block = f"""
Already used captions for this situation - every one of them is OFF LIMITS:
{listed}

Freshness rules:
- None of the captions above may be repeated, reworded or restructured: no shared joke, setup, wording or concept.
- Explore brand-new joke angles, scenarios, reactions and humour styles; do not simply change a few words of an excluded line.
- Keep writing about the same original situation and context, in the same language mix (Hindi, Hinglish, English) as before.
{retry_rule}"""

    return f"""You are a witty Indian meme writer for desi social media - Instagram captions, WhatsApp group forwards and Twitter/X punchlines.

Write meme captions for this situation:

Situation (may be Hindi, Hinglish or English):
\"\"\"{text}\"\"\"

Rules:
- Write exactly {CAPTION_COUNT} captions, each clearly different from the others.
{styles_rule}
- Mirror the language of the situation: Hindi in Devanagari, Hinglish, English or a natural mix - keep its vibe.
- Short and punchy: max 15 words, each caption works on its own as a meme line.
- Natural, witty and specific to this situation - like a funny friend texting, not a brand account.
- No numbering, labels, quotation marks, explanations, hashtags or preamble inside captions.
- No generic filler jokes; every caption must fit this exact situation.
- Friendly humour only: nothing offensive, hateful, abusive or targeted at any person or group.
- At most one emoji per caption, only if it truly fits.
{sticker_rule}{novelty_block}
Return only the JSON object, no other text:
{{{json_example}}}"""


def _normalize(caption: str) -> str:
    """Casefolded caption with punctuation collapsed, for duplicate checks."""
    text = re.sub(r"[^\w\s]", " ", caption.casefold(), flags=re.UNICODE)
    return re.sub(r"\s+", " ", text).strip()


def _too_similar(
    candidate: str,
    seen: list[tuple[str, frozenset[str]]],
    threshold: float = 0.6,
) -> bool:
    """True when a candidate duplicates or heavily overlaps an existing caption.

    ``seen`` holds (normalized text, word set) pairs for both the excluded
    captions and everything accepted in this call.
    """
    norm = _normalize(candidate)
    if not norm:
        return True
    words = frozenset(norm.split())
    for other_norm, other_words in seen:
        if other_norm == norm:
            return True
        if not words or not other_words:
            continue
        overlap = len(words & other_words) / len(words | other_words)
        if overlap >= threshold:
            return True
    return False


def _strip_noise(caption: str) -> str:
    """Remove wrapping quotes and numbering a model may add around a caption."""
    previous = None
    while previous != caption:
        previous = caption
        caption = caption.strip().strip(_QUOTES).strip()
        caption = _NUMBERED_PREFIX.sub("", caption, count=1).strip()
    return caption.strip(_QUOTES).strip()


def _first_emoji(value: str) -> str:
    """Extract the first emoji sequence from a string (empty if none)."""
    match = re.search(
        r"[\U0001F000-\U0001FAFF\u2600-\u27BF\u2B00-\u2BFF][\uFE0F\u200D]?"
        r"(?:\u200D[\U0001F000-\U0001FAFF][\uFE0F]?)?",
        value,
    )
    return match.group(0) if match else ""


def _clean_sticker(raw: object) -> StickerInfo | None:
    """Sanitize the sticker object Gemini returned; None if unusable."""
    if not isinstance(raw, dict):
        return None
    raw_text = raw.get("text")
    if not isinstance(raw_text, str):
        return None
    text = _strip_noise(raw_text)
    if not text:
        return None
    if len(text) > 70:
        head = text[:70].rsplit(" ", 1)[0]
        text = (head or text[:70]) + "…"
    raw_emoji = raw.get("emoji")
    emoji = _first_emoji(raw_emoji) if isinstance(raw_emoji, str) else ""
    return StickerInfo(text=text, emoji=emoji)


def _parse_response(
    response: types.GenerateContentResponse, mode: str
) -> tuple[list[str], StickerInfo | None]:
    """Turn a Gemini response into clean captions (and a sticker phrase, if asked)."""
    try:
        text = (response.text or "").strip()
    except Exception as exc:  # noqa: BLE001 - re-raised as a safe, typed error
        raise GenerationError("Gemini response had no readable text") from exc
    if not text:
        raise GenerationError("Gemini returned an empty response")

    text = _FENCE.sub("", text).strip()
    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        raise GenerationError("Gemini returned malformed JSON") from exc

    if isinstance(data, dict):
        items = data.get("captions")
    elif isinstance(data, list):
        items = data
    else:
        items = None
    if not isinstance(items, list):
        raise GenerationError("Unexpected response shape from Gemini")

    cleaned: list[str] = []
    seen: set[str] = set()
    for item in items:
        if not isinstance(item, str):
            continue
        caption = _strip_noise(item)
        if not caption or caption.casefold() in seen:
            continue
        seen.add(caption.casefold())
        cleaned.append(caption)

    if not cleaned:
        raise GenerationError("Gemini returned no usable captions")

    sticker = _clean_sticker(data.get("sticker")) if mode == "sticker" and isinstance(data, dict) else None
    return cleaned[:CAPTION_COUNT], sticker


def _call_gemini(
    prompt: str, mode: str, timeout_ms: int = REQUEST_TIMEOUT_MS
) -> tuple[list[str], StickerInfo | None]:
    """One Gemini round-trip. Raises on transport, API or parse failures."""
    client = genai.Client(
        api_key=settings.ai_api_key,
        http_options=types.HttpOptions(
            timeout=timeout_ms,
            # No SDK-level retries: free-tier quotas count every request attempt,
            # so retries are handled (and budgeted) by our own loop below.
            retry_options=types.HttpRetryOptions(attempts=1),
        ),
    )
    response = client.models.generate_content(
        model=settings.gemini_model,
        contents=prompt,
        config=types.GenerateContentConfig(
            response_mime_type="application/json",
            response_schema=_StickerPayload if mode == "sticker" else _CaptionList,
            temperature=0.9,
        ),
    )
    return _parse_response(response, mode)


def _redact(message: str) -> str:
    """Ensure the API key can never leak into logs."""
    key = settings.ai_api_key.strip()
    if key and key in message:
        return message.replace(key, "***")
    return message


def generate_content(payload: GenerateRequest) -> GenerateResponse:
    """Generate 5 AI captions for the user's situation. No fake fallbacks."""
    if not settings.ai_api_key.strip():
        logger.error("AI_API_KEY is not set in backend/.env")
        raise HTTPException(
            status_code=503,
            detail="AI generation is not configured: set AI_API_KEY in backend/.env and restart the server.",
        )

    exclude = [
        _strip_noise(c)
        for c in payload.exclude_captions
        if isinstance(c, str) and c.strip()
    ][:200]
    # Normalized view of everything that must never appear again: the excluded
    # punchlines from earlier batches plus whatever this call accepts.
    seen: list[tuple[str, frozenset[str]]] = []
    for caption in exclude:
        norm = _normalize(caption)
        if norm and all(norm != s for s, _ in seen):
            seen.append((norm, frozenset(norm.split())))

    prompt_text = payload.text.strip()
    logger.info(
        "Generating %s captions (mode=%s, exclude=%s) with model=%s",
        CAPTION_COUNT, payload.mode, len(exclude), settings.gemini_model,
    )
    captions: list[str] = []
    sticker: StickerInfo | None = None
    started = time.monotonic()

    for attempt in range(1, MAX_ATTEMPTS + 1):
        remaining = TOTAL_DEADLINE_SECONDS - (time.monotonic() - started)
        if remaining <= 1:
            # Out of budget: return what we have (or a clear error below)
            # rather than keep the client waiting.
            logger.warning(
                "Generation deadline reached after %.0fs (%s captions so far)",
                time.monotonic() - started, len(captions),
            )
            break
        if attempt > 1:
            # Exponential backoff: 2s, 4s, ... bounded by MAX_ATTEMPTS.
            time.sleep(min(BACKOFF_SECONDS * (2 ** (attempt - 2)), remaining / 2))
        # Each attempt sees the exclusions plus captions already accepted in
        # this call; later attempts demand stronger novelty. The per-call
        # timeout is clamped to whatever is left of the total budget.
        prompt = _build_prompt(
            prompt_text,
            payload.mode,
            exclude=exclude + captions,
            stronger=attempt > 1,
        )
        try:
            batch, found_sticker = _call_gemini(
                prompt,
                payload.mode,
                timeout_ms=int(
                    min(REQUEST_TIMEOUT_MS, (TOTAL_DEADLINE_SECONDS - (time.monotonic() - started)) * 1000)
                ),
            )
        except genai_errors.ClientError as exc:
            if exc.code == 429:
                logger.error("Gemini daily quota exhausted for model %s", settings.gemini_model)
                raise HTTPException(
                    status_code=503,
                    detail="AI usage limit reached for now. Please try again later.",
                ) from None
            if exc.code == 404:
                logger.error("Gemini model not found: %s", settings.gemini_model)
                raise HTTPException(
                    status_code=503,
                    detail=f"AI model '{settings.gemini_model}' is not available. Check GEMINI_MODEL in backend/.env.",
                ) from None
            logger.error(
                "Gemini rejected the request (attempt %s/%s): %s: %s",
                attempt,
                MAX_ATTEMPTS,
                type(exc).__name__,
                _redact(str(exc)),
            )
            break  # other client-side errors will not fix themselves
        except Exception as exc:  # noqa: BLE001 - converted to a safe 502 for the client
            logger.error(
                "Gemini request failed (attempt %s/%s): %s: %s",
                attempt,
                MAX_ATTEMPTS,
                type(exc).__name__,
                _redact(str(exc)),
            )
            continue
        if sticker is None and found_sticker is not None:
            sticker = found_sticker

        # Drop anything that duplicates an excluded or already-accepted caption
        # (exact match after normalization, or heavy word overlap).
        fresh: list[str] = []
        for caption in batch:
            if len(captions) + len(fresh) >= CAPTION_COUNT:
                break
            if _too_similar(caption, seen):
                continue
            norm = _normalize(caption)
            seen.append((norm, frozenset(norm.split())))
            fresh.append(caption)
        captions.extend(fresh)

        if len(captions) >= CAPTION_COUNT and (payload.mode != "sticker" or sticker is not None):
            break
        logger.warning(
            "Gemini returned %s fresh captions (attempt %s/%s), wanted %s",
            len(fresh),
            attempt,
            MAX_ATTEMPTS,
            CAPTION_COUNT,
        )

    if not captions:
        if exclude:
            raise HTTPException(
                status_code=502,
                detail="Could not create fresh punchlines right now. Please try again in a moment.",
            )
        raise HTTPException(
            status_code=502,
            detail="Meme generation failed right now. Please try again in a moment.",
        )
    if len(captions) < CAPTION_COUNT:
        logger.warning("Returning only %s captions; no fake padding added", len(captions))
    if payload.mode == "sticker" and sticker is None:
        logger.warning("No sticker phrase in the response; the UI will fall back to captions")

    message = (
        f"Generated {len(captions)} brand-new punchlines, none repeated ✨"
        if exclude
        else f"Generated {len(captions)} fresh captions just for you ✨"
    )
    return GenerateResponse(
        message=message,
        mode=payload.mode,
        captions=captions,
        image_url=None,
        sticker=sticker if payload.mode == "sticker" else None,
    )

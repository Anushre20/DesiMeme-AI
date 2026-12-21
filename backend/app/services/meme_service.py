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
REQUEST_TIMEOUT_MS = 90_000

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


def _build_prompt(text: str, mode: str) -> str:
    """Prompt for a creative Indian meme writer; five distinct formats required."""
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
    return f"""You are a witty Indian meme writer for desi social media - Instagram captions, WhatsApp group forwards and Twitter/X punchlines.

Write meme captions for this situation:

Situation (may be Hindi, Hinglish or English):
\"\"\"{text}\"\"\"

Rules:
- Write exactly {CAPTION_COUNT} captions, each clearly different from the others.
- Use five distinct styles, one per caption: (1) POV opener, (2) relatable reaction, (3) sarcastic one-liner, (4) dramatic exaggeration, (5) conversational humour.
- Mirror the language of the situation: Hindi in Devanagari, Hinglish, English or a natural mix - keep its vibe.
- Short and punchy: max 15 words, each caption works on its own as a meme line.
- Natural, witty and specific to this situation - like a funny friend texting, not a brand account.
- No numbering, labels, quotation marks, explanations, hashtags or preamble inside captions.
- No generic filler jokes; every caption must fit this exact situation.
- Friendly humour only: nothing offensive, hateful, abusive or targeted at any person or group.
- At most one emoji per caption, only if it truly fits.
{sticker_rule}
Return only the JSON object, no other text:
{{{json_example}}}"""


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


def _call_gemini(prompt: str, mode: str) -> tuple[list[str], StickerInfo | None]:
    """One Gemini round-trip. Raises on transport, API or parse failures."""
    client = genai.Client(
        api_key=settings.ai_api_key,
        http_options=types.HttpOptions(
            timeout=REQUEST_TIMEOUT_MS,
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

    prompt = _build_prompt(payload.text.strip(), payload.mode)
    logger.info(
        "Generating %s captions (mode=%s) with model=%s",
        CAPTION_COUNT, payload.mode, settings.gemini_model,
    )
    captions: list[str] = []
    sticker: StickerInfo | None = None

    for attempt in range(1, MAX_ATTEMPTS + 1):
        if attempt > 1:
            # Exponential backoff: 2s, 4s, ... bounded by MAX_ATTEMPTS.
            time.sleep(BACKOFF_SECONDS * (2 ** (attempt - 2)))
        try:
            batch, found_sticker = _call_gemini(prompt, payload.mode)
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
        if len(batch) > len(captions):
            captions = batch
        if len(captions) >= CAPTION_COUNT and (payload.mode != "sticker" or sticker is not None):
            break
        logger.warning(
            "Gemini returned %s usable captions (attempt %s/%s), wanted %s",
            len(batch),
            attempt,
            MAX_ATTEMPTS,
            CAPTION_COUNT,
        )

    if not captions:
        raise HTTPException(
            status_code=502,
            detail="Meme generation failed right now. Please try again in a moment.",
        )
    if len(captions) < CAPTION_COUNT:
        logger.warning("Returning only %s captions; no fake padding added", len(captions))
    if payload.mode == "sticker" and sticker is None:
        logger.warning("No sticker phrase in the response; the UI will fall back to captions")

    return GenerateResponse(
        message=f"Generated {len(captions)} fresh captions just for you ✨",
        mode=payload.mode,
        captions=captions,
        image_url=None,
        sticker=sticker if payload.mode == "sticker" else None,
    )

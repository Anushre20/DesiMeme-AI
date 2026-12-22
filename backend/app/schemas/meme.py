from typing import Literal
from pydantic import BaseModel, Field


class GenerateRequest(BaseModel):
    text: str = Field(min_length=1, max_length=1000)
    mode: Literal["meme", "sticker"] = "meme"
    # Punchlines from earlier batches for the same prompt; the service must not
    # repeat or reword any of them. Optional so existing clients keep working
    # (the service caps how many ever reach the prompt).
    exclude_captions: list[str] = Field(default_factory=list)


class StickerInfo(BaseModel):
    """Short generated sticker phrase plus its expression (sticker mode only)."""

    text: str = Field(min_length=1, max_length=200)
    emoji: str = ""


class GenerateResponse(BaseModel):
    message: str
    mode: Literal["meme", "sticker"]
    captions: list[str]
    image_url: str | None = None
    sticker: StickerInfo | None = None

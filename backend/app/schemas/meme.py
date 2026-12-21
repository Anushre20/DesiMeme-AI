from typing import Literal
from pydantic import BaseModel, Field


class GenerateRequest(BaseModel):
    text: str = Field(min_length=1, max_length=1000)
    mode: Literal["meme", "sticker"] = "meme"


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

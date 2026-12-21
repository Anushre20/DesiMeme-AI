from fastapi import APIRouter
from app.schemas.meme import GenerateRequest, GenerateResponse
from app.services.meme_service import generate_content

router = APIRouter(prefix="/api", tags=["Generation"])


@router.post("/generate", response_model=GenerateResponse)
def generate(payload: GenerateRequest):
    return generate_content(payload)

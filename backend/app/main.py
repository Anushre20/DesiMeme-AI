import logging

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.core.config import settings
from app.routes import generate, health, sticker

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
logging.getLogger("httpx").setLevel(logging.WARNING)  # keep SDK HTTP chatter out of the logs

logger = logging.getLogger("desimeme")
logger.info("DesiMeme AI backend starting | gemini_model=%s", settings.gemini_model)

app = FastAPI(
    title=settings.app_name,
    description="API for generating desi memes and stickers.",
    version="0.1.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[settings.frontend_url, "http://127.0.0.1:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(health.router)
app.include_router(generate.router)
app.include_router(sticker.router)


@app.get("/")
def root():
    return {"app": settings.app_name, "status": "running"}

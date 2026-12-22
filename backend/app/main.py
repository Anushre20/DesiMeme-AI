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

# Vite auto-increments its port (5173 -> 5174 -> ...) when the preferred port
# is already in use, and browsers may reach it via localhost, 127.0.0.1 or
# [::1]. Allow any local dev origin by port while still pinning the configured
# production origin from .env (FRONTEND_URL) - never a global wildcard.
# The Vercel deployment origin is listed explicitly so production works even
# when FRONTEND_URL is unset on the hosting provider.
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        settings.frontend_url,
        "https://desimemeai.vercel.app",
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    ],
    allow_origin_regex=r"^https?://(localhost|127\.0\.0\.1|\[::1\])(:\d+)?$",
    allow_credentials=True,
    allow_methods=["*"],  # POST, OPTIONS, GET, ...
    allow_headers=["*"],  # Content-Type, Authorization, ...
)

app.include_router(health.router)
app.include_router(generate.router)
app.include_router(sticker.router)


@app.get("/")
def root():
    return {"app": settings.app_name, "status": "running"}

from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

# Absolute path so backend/.env loads no matter which directory the server
# (or the test runner) is started from.
ENV_FILE = Path(__file__).resolve().parents[2] / ".env"


class Settings(BaseSettings):
    app_name: str = "DesiMeme AI"
    environment: str = "development"
    frontend_url: str = "http://localhost:5173"
    ai_api_key: str = ""
    gemini_model: str = "gemini-3.5-flash-lite"
    # Background-removal model. u2netp (4.4 MB) peaks near ~400 MB RSS; the
    # full u2net (168 MB) peaks near ~570 MB which exceeds the 512 MB limit of
    # low-memory hosts (Render free) and gets the process OOM-killed. Masks
    # agree 98.6% (IoU) between the two, so quality is preserved. Set
    # CUTOUT_MODEL=u2net for the full-quality model on bigger instances.
    cutout_model: str = "u2netp"

    model_config = SettingsConfigDict(env_file=ENV_FILE, extra="ignore")


settings = Settings()

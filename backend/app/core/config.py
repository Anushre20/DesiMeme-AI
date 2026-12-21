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

    model_config = SettingsConfigDict(env_file=ENV_FILE, extra="ignore")


settings = Settings()

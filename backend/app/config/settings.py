from functools import lru_cache
from pathlib import Path
from typing import List
from pydantic_settings import BaseSettings, SettingsConfigDict

_BACKEND_ENV_FILE = Path(__file__).resolve().parent.parent.parent / ".env"


class Settings(BaseSettings):
    """Application configuration loaded from environment variables or .env file."""

    app_name: str = "VisionMate API"
    app_env: str = "development"
    debug: bool = True
    port: int = 8000
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"

    # Google Gemini API (Primary AI for Chat, Vision, OCR, Summarization, Translation, Currency)
    gemini_api_key: str = ""
    gemini_model: str = "gemini-3.5-flash-lite"
    # Optional configurable pricing per 1M tokens in USD (negative = unavailable, 0.0 = confirmed free tier)
    gemini_input_price_per_1m_usd: float = 0.0
    gemini_output_price_per_1m_usd: float = 0.0
    gemini_billing_tier: str = "free_tier"  # free_tier | paid | unavailable

    # Groq Cloud API (Retained for Whisper Speech-to-Text only)
    groq_api_key: str = ""
    groq_whisper_model: str = "whisper-large-v3-turbo"

    # MongoDB
    mongodb_uri: str = "mongodb://localhost:27017"
    mongodb_db_name: str = "visionmate"

    # Upload limits
    max_upload_size_mb: int = 10

    # Authentication & Sessions
    auth_secret_key: str = ""
    jwt_secret: str = ""
    session_ttl_hours: int = 24
    allow_in_memory_db: bool = False

    google_client_id: str = ""
    # Langfuse (optional)
    langfuse_public_key: str = ""
    langfuse_secret_key: str = ""
    langfuse_host: str = "https://cloud.langfuse.com"

    model_config = SettingsConfigDict(
        env_file=str(_BACKEND_ENV_FILE),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @property
    def cors_origin_list(self) -> List[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    @property
    def max_upload_bytes(self) -> int:
        return self.max_upload_size_mb * 1024 * 1024

    @property
    def gemini_configured(self) -> bool:
        key = (self.gemini_api_key or "").strip()
        return bool(key) and key not in ("your_actual_gemini_api_key", "your_gemini_api_key_here")

    @property
    def groq_configured(self) -> bool:
        key = (self.groq_api_key or "").strip()
        return bool(key) and key not in ("your_groq_api_key_here", "your_groq_api_key_for_whisper_stt")

    @property
    def effective_auth_secret(self) -> str:
        return (self.auth_secret_key or self.jwt_secret or "").strip()

    @property
    def auth_secret_configured(self) -> bool:
        return bool(self.effective_auth_secret)

    @property
    def google_configured(self) -> bool:
        client_id = (self.google_client_id or "").strip()
        return bool(client_id) and client_id not in (
            "your_google_client_id",
            "your_google_client_id_here",
        )

    @property
    def mongodb_uri_configured(self) -> bool:
        uri = (self.mongodb_uri or "").strip()
        if not uri or not (uri.startswith("mongodb://") or uri.startswith("mongodb+srv://")):
            return False
        if self.app_env.lower() == "production" and ("localhost" in uri or "127.0.0.1" in uri):
            return False
        return True


@lru_cache()
def get_settings() -> Settings:
    return Settings()

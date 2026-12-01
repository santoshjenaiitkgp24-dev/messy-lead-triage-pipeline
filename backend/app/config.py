from functools import lru_cache
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application configuration loaded from environment variables or .env."""

    llm_provider: str = "groq"
    groq_api_key: str = ""
    gemini_api_key: str = ""
    groq_model: str = "llama-3.3-70b-versatile"
    gemini_model: str = "gemini-2.5-flash"

    database_url: str = "sqlite:///./leads.db"
    default_webhook_url: str = ""
    cors_origins: str = "*"

    llm_timeout_seconds: float = 15.0
    enrichment_timeout_seconds: float = 5.0
    csv_concurrency_limit: int = 3

    model_config = SettingsConfigDict(
        env_file=(".env", "../.env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )


@lru_cache
def get_settings() -> Settings:
    return Settings()

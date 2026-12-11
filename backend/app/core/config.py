"""Application settings, loaded from environment variables (see .env.example)."""

from functools import lru_cache
from typing import Annotated, Literal

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_name: str = "AI-Powered CRM"
    environment: Literal["local", "test", "production"] = "local"
    log_level: str = "INFO"
    api_prefix: str = "/api/v1"

    database_url: str = "postgresql+asyncpg://crm:crm@localhost:5432/crm"
    redis_url: str = "redis://localhost:6379/0"

    # Security. JWT_SECRET has no default on purpose: the app refuses to start without one.
    jwt_secret: SecretStr = Field(min_length=32)
    jwt_algorithm: str = "HS256"
    access_token_ttl_minutes: int = 15
    refresh_token_ttl_days: int = 14
    invitation_ttl_hours: int = 72
    refresh_cookie_name: str = "crm_refresh"
    refresh_cookie_secure: bool = True

    # Comma-separated in the environment, e.g. CORS_ORIGINS=http://a.com,http://b.com
    reminder_interval_seconds: float = 60.0

    # AI email assistant. "template" needs no key and no network; it is the default so the app
    # always works. "anthropic" reads ANTHROPIC_API_KEY; "ollama" talks to a local Ollama server.
    llm_provider: Literal["template", "anthropic", "ollama"] = "template"
    llm_model: str | None = None  # provider default when unset
    anthropic_api_key: SecretStr | None = None
    ollama_base_url: str = "http://localhost:11434"
    llm_timeout_seconds: float = 60.0
    ai_drafts_per_hour: int = 30

    cors_origins: Annotated[list[str], NoDecode] = ["http://localhost:5173"]

    @field_validator("cors_origins", mode="before")
    @classmethod
    def _split_origins(cls, value: object) -> object:
        if isinstance(value, str) and not value.startswith("["):
            return [origin.strip() for origin in value.split(",") if origin.strip()]
        return value


@lru_cache
def get_settings() -> Settings:
    return Settings()  # jwt_secret etc. come from the environment

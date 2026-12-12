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

    # Brute-force protection on the public auth endpoints (Redis, shared by all workers).
    auth_rate_limit_enabled: bool = True
    login_attempts_per_email: int = 10
    login_attempts_per_ip: int = 50
    login_window_seconds: int = 900
    signups_per_ip_per_hour: int = 10

    cors_origins: Annotated[list[str], NoDecode] = ["http://localhost:5173"]

    @field_validator("cors_origins", mode="before")
    @classmethod
    def _split_origins(cls, value: object) -> object:
        if isinstance(value, str) and not value.startswith("["):
            return [origin.strip() for origin in value.split(",") if origin.strip()]
        return value


class UnsafeSettingsError(RuntimeError):
    pass


def production_problems(settings: Settings) -> list[str]:
    """Development defaults that must never reach production. Empty outside production."""
    if settings.environment != "production":
        return []
    problems = []
    if not settings.refresh_cookie_secure:
        problems.append("REFRESH_COOKIE_SECURE must be true (cookies only over HTTPS)")
    if any(weak in settings.database_url for weak in (":crm@", ":change-me@")):
        problems.append("DATABASE_URL uses a development or example password")
    if "change-me" in settings.jwt_secret.get_secret_value():
        problems.append("JWT_SECRET is still the example value")
    for origin in settings.cors_origins:
        if origin == "*" or not origin.startswith("https://"):
            problems.append(f"CORS_ORIGINS entry {origin!r} must be an https:// origin")
    if settings.llm_provider == "anthropic" and settings.anthropic_api_key is None:
        problems.append("LLM_PROVIDER=anthropic needs ANTHROPIC_API_KEY")
    if not settings.auth_rate_limit_enabled:
        problems.append("AUTH_RATE_LIMIT_ENABLED must stay on in production")
    return problems


@lru_cache
def get_settings() -> Settings:
    settings = Settings()  # jwt_secret etc. come from the environment
    # Checked here rather than in a pydantic validator, whose error would echo the input
    # values (secrets included) into the logs. Every problem is reported at once.
    problems = production_problems(settings)
    if problems:
        raise UnsafeSettingsError("Unsafe production settings: " + "; ".join(problems))
    return settings

import pytest
from pydantic import ValidationError

from app.core.config import Settings, production_problems

SECRET = "x" * 40


def test_cors_origins_accepts_comma_separated_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CORS_ORIGINS", "http://a.example, http://b.example")
    settings = Settings(jwt_secret=SECRET)  # type: ignore[arg-type]
    assert settings.cors_origins == ["http://a.example", "http://b.example"]


def test_missing_or_short_jwt_secret_is_rejected(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("JWT_SECRET", raising=False)
    with pytest.raises(ValidationError):
        Settings(_env_file=None)  # type: ignore[call-arg]
    with pytest.raises(ValidationError):
        Settings(jwt_secret="too-short", _env_file=None)  # type: ignore[arg-type, call-arg]


def _production(**overrides: object) -> Settings:
    values: dict[str, object] = {
        "environment": "production",
        "jwt_secret": SECRET,
        "database_url": "postgresql+asyncpg://crm:s3cure-long-password@db:5432/crm",
        "refresh_cookie_secure": True,
        "cors_origins": [],
        "auth_rate_limit_enabled": True,
        "app_base_url": "https://crm.example.com",
        "_env_file": None,
        **overrides,
    }
    return Settings(**values)  # type: ignore[arg-type]


def test_production_accepts_safe_settings(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("CORS_ORIGINS", raising=False)
    assert production_problems(_production()) == []
    assert production_problems(_production(cors_origins=["https://crm.example.com"])) == []


def test_production_rejects_development_defaults_all_at_once() -> None:
    message = "; ".join(
        production_problems(
            _production(
                refresh_cookie_secure=False,
                database_url="postgresql+asyncpg://crm:crm@db:5432/crm",
                cors_origins=["http://localhost:5173", "*"],
                llm_provider="anthropic",
                auth_rate_limit_enabled=False,
                app_base_url="http://localhost:8080",
                email_backend="smtp",
                smtp_security="none",
                smtp_username="mailer",
            )
        )
    )
    for expected in (
        "REFRESH_COOKIE_SECURE",
        "DATABASE_URL",
        "'http://localhost:5173'",
        "'*'",
        "ANTHROPIC_API_KEY",
        "AUTH_RATE_LIMIT_ENABLED",
        "APP_BASE_URL",
        "SMTP_SECURITY=none",
        "SMTP_PASSWORD",
    ):
        assert expected in message


def test_development_defaults_are_fine_outside_production() -> None:
    settings = Settings(jwt_secret=SECRET, refresh_cookie_secure=False, _env_file=None)  # type: ignore[arg-type, call-arg]
    assert production_problems(settings) == []


def test_get_settings_refuses_unsafe_production_without_echoing_secrets(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from app.core.config import UnsafeSettingsError, get_settings

    monkeypatch.setenv("ENVIRONMENT", "production")
    monkeypatch.setenv("REFRESH_COOKIE_SECURE", "true")
    monkeypatch.setenv("JWT_SECRET", "change-me-" + "s" * 40)
    get_settings.cache_clear()
    try:
        with pytest.raises(UnsafeSettingsError) as excinfo:
            get_settings()
    finally:
        get_settings.cache_clear()
    assert "JWT_SECRET is still the example value" in str(excinfo.value)
    assert "sssss" not in str(excinfo.value)

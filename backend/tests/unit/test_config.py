import pytest
from pydantic import ValidationError

from app.core.config import Settings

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

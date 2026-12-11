import uuid
from datetime import UTC, datetime, timedelta

import jwt
import pytest

from app.core.config import get_settings
from app.core.exceptions import AuthenticationError
from app.core.security import (
    create_access_token,
    decode_access_token,
    hash_password,
    hash_token,
    verify_password,
)


def test_password_hash_is_argon2_and_verifies() -> None:
    hashed = hash_password("a-long-password-123")
    assert hashed.startswith("$argon2id$")
    assert verify_password("a-long-password-123", hashed)
    assert not verify_password("wrong-password", hashed)


def test_verify_password_without_hash_returns_false() -> None:
    assert verify_password("anything", None) is False


def test_access_token_round_trip() -> None:
    user_id, org_id = uuid.uuid4(), uuid.uuid4()
    claims = decode_access_token(
        create_access_token(user_id=user_id, organization_id=org_id, role="admin")
    )
    assert claims["sub"] == str(user_id)
    assert claims["org"] == str(org_id)
    assert claims["role"] == "admin"


def _encode(claims: dict[str, object], secret: str | None = None) -> str:
    settings = get_settings()
    return jwt.encode(claims, secret or settings.jwt_secret.get_secret_value(), "HS256")


def test_expired_token_rejected() -> None:
    past = datetime.now(UTC) - timedelta(hours=1)
    token = _encode({"sub": "x", "type": "access", "iat": past, "exp": past + timedelta(minutes=1)})
    with pytest.raises(AuthenticationError, match="expired"):
        decode_access_token(token)


def test_token_signed_with_other_secret_rejected() -> None:
    now = datetime.now(UTC)
    token = _encode(
        {"sub": "x", "type": "access", "iat": now, "exp": now + timedelta(minutes=5)},
        secret="some-other-secret-that-is-long-enough-123",
    )
    with pytest.raises(AuthenticationError):
        decode_access_token(token)


def test_non_access_token_type_rejected() -> None:
    now = datetime.now(UTC)
    token = _encode({"sub": "x", "type": "refresh", "iat": now, "exp": now + timedelta(minutes=5)})
    with pytest.raises(AuthenticationError, match="type"):
        decode_access_token(token)


def test_token_hash_is_deterministic_and_not_plaintext() -> None:
    assert hash_token("abc") == hash_token("abc")
    assert hash_token("abc") != "abc"
    assert len(hash_token("abc")) == 64

import uuid

import pytest
from httpx import AsyncClient
from redis.asyncio import Redis

from app.core.config import get_settings
from app.modules.auth import router as auth_router
from tests.conftest import PASSWORD, Org


@pytest.fixture
async def redis_available() -> None:
    try:
        redis = Redis.from_url(get_settings().redis_url, socket_connect_timeout=1)
        await redis.ping()
        await redis.aclose()
    except Exception:
        pytest.skip("redis not available")


@pytest.fixture
def rate_limits_on(monkeypatch: pytest.MonkeyPatch, redis_available: None) -> None:
    settings = auth_router.settings
    monkeypatch.setattr(settings, "auth_rate_limit_enabled", True)
    monkeypatch.setattr(settings, "login_attempts_per_email", 3)
    monkeypatch.setattr(settings, "login_attempts_per_ip", 1000)


async def test_api_responses_carry_security_headers(client: AsyncClient, acme: Org) -> None:
    response = await client.post(
        "/api/v1/auth/login", json={"email": acme.admin.email, "password": PASSWORD}
    )
    assert response.status_code == 200
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["x-frame-options"] == "DENY"
    assert response.headers["referrer-policy"] == "no-referrer"
    assert response.headers["cache-control"] == "no-store"
    assert "default-src 'none'" in response.headers["content-security-policy"]

    error = await client.get("/api/v1/leads")
    assert error.status_code == 401 and error.headers["cache-control"] == "no-store"


async def test_login_is_rate_limited_per_email(
    client: AsyncClient, acme: Org, rate_limits_on: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    # A fresh address per run: Redis counters are not rolled back between tests.
    email = f"{uuid.uuid4().hex[:10]}@example.com"
    acme.admin.email = email
    for _ in range(3):
        wrong = await client.post(
            "/api/v1/auth/login", json={"email": email, "password": "wrong-password-123"}
        )
        assert wrong.status_code == 401
    blocked = await client.post("/api/v1/auth/login", json={"email": email, "password": PASSWORD})
    assert blocked.status_code == 429
    assert blocked.headers["content-type"].startswith("application/problem+json")
    assert 0 < int(blocked.headers["retry-after"]) <= 900

    # Same email in different case is the same bucket; another account is unaffected.
    upper = await client.post(
        "/api/v1/auth/login", json={"email": email.upper(), "password": PASSWORD}
    )
    assert upper.status_code == 429
    other = await client.post(
        "/api/v1/auth/login", json={"email": acme.manager.email, "password": PASSWORD}
    )
    assert other.status_code == 200


async def test_login_is_rate_limited_per_ip(
    client: AsyncClient, acme: Org, rate_limits_on: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    settings = auth_router.settings
    monkeypatch.setattr(settings, "login_attempts_per_email", 1000)
    monkeypatch.setattr(settings, "login_attempts_per_ip", 2)
    # Unique window key per run, so earlier runs against the same Redis don't interfere.
    monkeypatch.setattr(settings, "login_window_seconds", 900 + uuid.uuid4().int % 600)
    statuses = [
        (
            await client.post(
                "/api/v1/auth/login",
                json={"email": f"{uuid.uuid4().hex[:8]}@example.com", "password": "x" * 12},
            )
        ).status_code
        for _ in range(3)
    ]
    assert statuses == [401, 401, 429]


async def test_limiter_fails_open_without_redis(
    client: AsyncClient, acme: Org, monkeypatch: pytest.MonkeyPatch
) -> None:
    settings = get_settings()
    monkeypatch.setattr(auth_router.settings, "auth_rate_limit_enabled", True)
    monkeypatch.setattr(settings, "redis_url", "redis://127.0.0.1:1/0")
    response = await client.post(
        "/api/v1/auth/login", json={"email": acme.admin.email, "password": PASSWORD}
    )
    assert response.status_code == 200

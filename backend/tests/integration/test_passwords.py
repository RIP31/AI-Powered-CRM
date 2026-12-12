import re
import uuid
from datetime import UTC, datetime, timedelta

import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.audit.models import AuditLog
from app.modules.auth import router as auth_router
from app.modules.auth.models import PasswordResetToken, RefreshToken
from app.modules.mail.models import EmailMessage
from tests.conftest import PASSWORD, Org, auth_headers

NEW_PASSWORD = "a-brand-new-password-42"
FORGOT = "/api/v1/auth/forgot-password"
RESET = "/api/v1/auth/reset-password"
CHANGE = "/api/v1/auth/change-password"


async def _emails(session: AsyncSession, kind: str) -> list[EmailMessage]:
    rows = await session.scalars(
        select(EmailMessage).where(EmailMessage.kind == kind).order_by(EmailMessage.created_at)
    )
    return list(rows)


def _token_from(body: str) -> str:
    match = re.search(r"/reset-password\?token=(\S+)", body)
    assert match, body
    return match.group(1)


async def _login(client: AsyncClient, email: str, password: str) -> int:
    response = await client.post("/api/v1/auth/login", json={"email": email, "password": password})
    return response.status_code


async def test_forgot_and_reset_password(
    client: AsyncClient, session: AsyncSession, acme: Org
) -> None:
    user = acme.rep_a
    assert await _login(client, user.email, PASSWORD) == 200
    old_access = auth_headers(user)

    response = await client.post(FORGOT, json={"email": user.email.upper()})
    assert response.status_code == 202
    (email,) = await _emails(session, "password_reset")
    assert email.to_address == user.email
    assert email.sensitive is True
    assert email.body.count("http://localhost:8080/reset-password?token=") == 1
    token = _token_from(email.body)
    # Only the hash is stored.
    stored = (await session.scalars(select(PasswordResetToken))).one()
    assert stored.token_hash != token and token not in stored.token_hash

    before = list(
        await session.scalars(select(RefreshToken).where(RefreshToken.user_id == user.id))
    )
    assert before
    reset = await client.post(RESET, json={"token": token, "password": NEW_PASSWORD})
    assert reset.status_code == 204
    assert await _login(client, user.email, NEW_PASSWORD) == 200
    assert await _login(client, user.email, PASSWORD) == 401

    # Single use.
    again = await client.post(RESET, json={"token": token, "password": "another-password-99"})
    assert again.status_code == 401

    # Every earlier session ends: refresh tokens revoked, older access tokens rejected.
    for token_row in before:
        await session.refresh(token_row)
        assert token_row.revoked_at is not None
    user.password_changed_at = datetime.now(UTC) + timedelta(seconds=2)
    assert (await client.get("/api/v1/auth/me", headers=old_access)).status_code == 401

    (notice,) = await _emails(session, "password_changed")
    assert notice.to_address == user.email and "reset" in notice.body
    actions = set(await session.scalars(select(AuditLog.action)))
    assert {"auth.password_reset_requested", "auth.password_reset"} <= actions


async def test_forgot_password_does_not_reveal_accounts(
    client: AsyncClient, session: AsyncSession, acme: Org
) -> None:
    unknown = await client.post(FORGOT, json={"email": "nobody@example.com"})
    known = await client.post(FORGOT, json={"email": acme.rep_a.email})
    assert unknown.status_code == known.status_code == 202
    assert unknown.json() == known.json()
    assert len(await _emails(session, "password_reset")) == 1


async def test_inactive_users_get_no_reset_link(
    client: AsyncClient, session: AsyncSession, acme: Org
) -> None:
    acme.rep_b.is_active = False
    await session.flush()
    await client.post(FORGOT, json={"email": acme.rep_b.email})
    assert await _emails(session, "password_reset") == []


async def test_only_the_newest_link_works(
    client: AsyncClient, session: AsyncSession, acme: Org
) -> None:
    await client.post(FORGOT, json={"email": acme.rep_a.email})
    await client.post(FORGOT, json={"email": acme.rep_a.email})
    first, second = await _emails(session, "password_reset")
    old = await client.post(
        RESET, json={"token": _token_from(first.body), "password": NEW_PASSWORD}
    )
    assert old.status_code == 401
    new = await client.post(
        RESET, json={"token": _token_from(second.body), "password": NEW_PASSWORD}
    )
    assert new.status_code == 204


async def test_expired_link_is_refused(
    client: AsyncClient, session: AsyncSession, acme: Org
) -> None:
    await client.post(FORGOT, json={"email": acme.rep_a.email})
    (email,) = await _emails(session, "password_reset")
    token = (await session.scalars(select(PasswordResetToken))).one()
    token.expires_at = datetime.now(UTC) - timedelta(seconds=1)
    await session.flush()
    response = await client.post(
        RESET, json={"token": _token_from(email.body), "password": NEW_PASSWORD}
    )
    assert response.status_code == 401


async def test_reset_requires_a_strong_password(client: AsyncClient) -> None:
    response = await client.post(RESET, json={"token": "x" * 20, "password": "short"})
    assert response.status_code == 422


async def test_change_password(client: AsyncClient, session: AsyncSession, acme: Org) -> None:
    user = acme.manager
    response = await client.post(
        CHANGE,
        json={"current_password": PASSWORD, "new_password": NEW_PASSWORD},
        headers=auth_headers(user),
    )
    assert response.status_code == 200
    assert response.json()["access_token"]
    assert "crm_refresh" in response.headers["set-cookie"]
    assert await _login(client, user.email, NEW_PASSWORD) == 200
    assert await _login(client, user.email, PASSWORD) == 401
    (notice,) = await _emails(session, "password_changed")
    assert notice.to_address == user.email
    # The fresh token from the response keeps working.
    fresh = {"Authorization": f"Bearer {response.json()['access_token']}"}
    assert (await client.get("/api/v1/auth/me", headers=fresh)).status_code == 200


async def test_change_password_checks_current_password(client: AsyncClient, acme: Org) -> None:
    wrong = await client.post(
        CHANGE,
        json={"current_password": "not-my-password", "new_password": NEW_PASSWORD},
        headers=auth_headers(acme.rep_a),
    )
    assert wrong.status_code == 400
    assert "current password" in wrong.json()["detail"]
    same = await client.post(
        CHANGE,
        json={"current_password": PASSWORD, "new_password": PASSWORD},
        headers=auth_headers(acme.rep_a),
    )
    assert same.status_code == 400


async def test_change_password_needs_sign_in(client: AsyncClient) -> None:
    response = await client.post(
        CHANGE, json={"current_password": PASSWORD, "new_password": NEW_PASSWORD}
    )
    assert response.status_code == 401


@pytest.fixture
async def redis_available() -> None:
    from redis.asyncio import Redis

    from app.core.config import get_settings

    try:
        redis = Redis.from_url(get_settings().redis_url, socket_connect_timeout=1)
        await redis.ping()
        await redis.aclose()
    except Exception:
        pytest.skip("redis not available")


async def test_forgot_password_is_rate_limited_per_email(
    client: AsyncClient, acme: Org, redis_available: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    settings = auth_router.settings
    monkeypatch.setattr(settings, "auth_rate_limit_enabled", True)
    monkeypatch.setattr(settings, "password_resets_per_email_per_hour", 2)
    email = f"{uuid.uuid4().hex[:10]}@example.com"  # fresh Redis bucket per run
    statuses = [(await client.post(FORGOT, json={"email": email})).status_code for _ in range(3)]
    assert statuses == [202, 202, 429]

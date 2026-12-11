from httpx import AsyncClient

from app.core.permissions import Role
from tests.conftest import PASSWORD, UserFactory, auth_headers

COOKIE = "crm_refresh"
REGISTER = {
    "organization_name": "Acme Ltd",
    "full_name": "Ada Admin",
    "email": "Ada@Example.com",
    "password": "a-very-long-password",
}


async def _with_cookie(client: AsyncClient, path: str, token: str):  # type: ignore[no-untyped-def]
    """POST with exactly this refresh token, ignoring whatever the client's cookie jar holds."""
    client.cookies.clear()
    return await client.post(path, headers={"Cookie": f"{COOKIE}={token}"})


async def _login(client: AsyncClient, email: str, password: str = PASSWORD):  # type: ignore[no-untyped-def]
    return await client.post("/api/v1/auth/login", json={"email": email, "password": password})


async def test_register_creates_org_admin_and_sets_refresh_cookie(client: AsyncClient) -> None:
    response = await client.post("/api/v1/auth/register", json=REGISTER)
    assert response.status_code == 201
    assert response.json()["token_type"] == "bearer"
    set_cookie = response.headers["set-cookie"].lower()
    assert "httponly" in set_cookie and "path=/api/v1/auth" in set_cookie
    assert "samesite=strict" in set_cookie

    me = await client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {response.json()['access_token']}"},
    )
    assert me.status_code == 200
    assert me.json()["role"] == "admin"
    assert me.json()["email"] == "ada@example.com"  # normalised to lower case


async def test_register_duplicate_email_conflicts_case_insensitively(client: AsyncClient) -> None:
    await client.post("/api/v1/auth/register", json=REGISTER)
    again = await client.post(
        "/api/v1/auth/register", json={**REGISTER, "email": "ADA@example.com"}
    )
    assert again.status_code == 409
    assert again.headers["content-type"] == "application/problem+json"


async def test_register_rejects_short_password(client: AsyncClient) -> None:
    response = await client.post("/api/v1/auth/register", json={**REGISTER, "password": "short"})
    assert response.status_code == 422
    assert response.json()["errors"][0]["loc"] == ["body", "password"]


async def test_login_success_and_failure_messages_do_not_leak(
    client: AsyncClient, factory: UserFactory
) -> None:
    org = await factory.org()
    user = await factory.user(org, email="rep@example.com")

    ok = await _login(client, "REP@example.com")
    assert ok.status_code == 200
    assert ok.json()["expires_in"] == 15 * 60

    wrong_password = await _login(client, user.email, "not-the-password")
    unknown_email = await _login(client, "nobody@example.com")
    assert wrong_password.status_code == unknown_email.status_code == 401
    assert wrong_password.json()["detail"] == unknown_email.json()["detail"]


async def test_inactive_user_cannot_login_or_use_existing_token(
    client: AsyncClient, factory: UserFactory
) -> None:
    org = await factory.org()
    user = await factory.user(org, is_active=False)
    assert (await _login(client, user.email)).status_code == 401
    assert (await client.get("/api/v1/auth/me", headers=auth_headers(user))).status_code == 401


async def test_protected_route_requires_bearer_token(client: AsyncClient) -> None:
    missing = await client.get("/api/v1/auth/me")
    assert missing.status_code == 401
    assert missing.headers["www-authenticate"] == "Bearer"
    garbage = await client.get("/api/v1/auth/me", headers={"Authorization": "Bearer nope"})
    assert garbage.status_code == 401


async def test_refresh_rotates_token(client: AsyncClient, factory: UserFactory) -> None:
    org = await factory.org()
    user = await factory.user(org)
    first = (await _login(client, user.email)).cookies[COOKIE]

    refreshed = await _with_cookie(client, "/api/v1/auth/refresh", first)
    assert refreshed.status_code == 200
    second = refreshed.cookies[COOKIE]
    assert second != first
    assert (
        await client.get(
            "/api/v1/auth/me",
            headers={"Authorization": f"Bearer {refreshed.json()['access_token']}"},
        )
    ).status_code == 200


async def test_reusing_rotated_refresh_token_revokes_whole_family(
    client: AsyncClient, factory: UserFactory
) -> None:
    org = await factory.org()
    user = await factory.user(org)
    first = (await _login(client, user.email)).cookies[COOKIE]
    second = (await _with_cookie(client, "/api/v1/auth/refresh", first)).cookies[COOKIE]

    replay = await _with_cookie(client, "/api/v1/auth/refresh", first)
    assert replay.status_code == 401
    assert "reuse" in replay.json()["detail"]
    # The legitimate latest token is now dead too: the attacker and the user both sign in again.
    assert (await _with_cookie(client, "/api/v1/auth/refresh", second)).status_code == 401


async def test_logout_revokes_refresh_token(client: AsyncClient, factory: UserFactory) -> None:
    org = await factory.org()
    user = await factory.user(org)
    token = (await _login(client, user.email)).cookies[COOKIE]
    assert (await _with_cookie(client, "/api/v1/auth/logout", token)).status_code == 204
    assert (await _with_cookie(client, "/api/v1/auth/refresh", token)).status_code == 401


async def test_refresh_without_cookie_is_rejected(client: AsyncClient) -> None:
    assert (await client.post("/api/v1/auth/refresh")).status_code == 401


async def test_deactivated_user_cannot_refresh(client: AsyncClient, factory: UserFactory) -> None:
    org = await factory.org()
    admin = await factory.user(org, Role.ADMIN)
    rep = await factory.user(org)
    token = (await _login(client, rep.email)).cookies[COOKIE]
    await client.patch(
        f"/api/v1/users/{rep.id}", json={"is_active": False}, headers=auth_headers(admin)
    )
    assert (await _with_cookie(client, "/api/v1/auth/refresh", token)).status_code == 401

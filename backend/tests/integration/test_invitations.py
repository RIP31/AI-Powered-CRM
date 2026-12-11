from datetime import UTC, datetime, timedelta

from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.permissions import Role
from app.modules.auth.models import Invitation
from tests.conftest import UserFactory, auth_headers

NEW_PASSWORD = "brand-new-password-1"


async def test_admin_invites_and_invitee_joins_with_role(
    client: AsyncClient, factory: UserFactory
) -> None:
    org = await factory.org()
    admin = await factory.user(org, Role.ADMIN)
    created = await client.post(
        "/api/v1/users/invitations",
        json={"email": "New.Manager@example.com", "role": "manager"},
        headers=auth_headers(admin),
    )
    assert created.status_code == 201
    token = created.json()["token"]

    pending = await client.get("/api/v1/users/invitations", headers=auth_headers(admin))
    assert [i["email"] for i in pending.json()] == ["new.manager@example.com"]
    assert "token" not in pending.json()[0]

    accepted = await client.post(
        "/api/v1/auth/accept-invitation",
        json={"token": token, "full_name": "Nia Manager", "password": NEW_PASSWORD},
    )
    assert accepted.status_code == 201
    me = await client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {accepted.json()['access_token']}"},
    )
    assert me.json()["role"] == "manager"
    assert me.json()["organization_id"] == str(org.id)

    # Single use.
    again = await client.post(
        "/api/v1/auth/accept-invitation",
        json={"token": token, "full_name": "Someone", "password": NEW_PASSWORD},
    )
    assert again.status_code == 401


async def test_non_admin_cannot_invite(client: AsyncClient, factory: UserFactory) -> None:
    org = await factory.org()
    for role in (Role.MANAGER, Role.SALES_REP):
        user = await factory.user(org, role)
        response = await client.post(
            "/api/v1/users/invitations",
            json={"email": "x@example.com", "role": "admin"},
            headers=auth_headers(user),
        )
        assert response.status_code == 403


async def test_cannot_invite_existing_user(client: AsyncClient, factory: UserFactory) -> None:
    org = await factory.org()
    admin = await factory.user(org, Role.ADMIN)
    response = await client.post(
        "/api/v1/users/invitations",
        json={"email": admin.email, "role": "sales_rep"},
        headers=auth_headers(admin),
    )
    assert response.status_code == 409


async def test_expired_invitation_rejected(
    client: AsyncClient, factory: UserFactory, session: AsyncSession
) -> None:
    org = await factory.org()
    admin = await factory.user(org, Role.ADMIN)
    created = await client.post(
        "/api/v1/users/invitations",
        json={"email": "late@example.com", "role": "sales_rep"},
        headers=auth_headers(admin),
    )
    invitation = (await session.scalars(select(Invitation))).one()
    invitation.expires_at = datetime.now(UTC) - timedelta(minutes=1)
    await session.flush()
    response = await client.post(
        "/api/v1/auth/accept-invitation",
        json={"token": created.json()["token"], "full_name": "Late", "password": NEW_PASSWORD},
    )
    assert response.status_code == 401


async def test_invite_to_team_from_other_org_is_rejected(
    client: AsyncClient, factory: UserFactory
) -> None:
    org_a, org_b = await factory.org("A"), await factory.org("B")
    admin_a, admin_b = await factory.user(org_a, Role.ADMIN), await factory.user(org_b, Role.ADMIN)
    team_b = await client.post(
        "/api/v1/teams", json={"name": "B team"}, headers=auth_headers(admin_b)
    )
    response = await client.post(
        "/api/v1/users/invitations",
        json={"email": "x@example.com", "role": "sales_rep", "team_id": team_b.json()["id"]},
        headers=auth_headers(admin_a),
    )
    assert response.status_code == 404

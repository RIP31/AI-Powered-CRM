from httpx import AsyncClient

from app.core.permissions import Role
from tests.conftest import UserFactory, auth_headers


async def test_admin_creates_team_and_manager_joins_it(
    client: AsyncClient, factory: UserFactory
) -> None:
    org = await factory.org()
    admin = await factory.user(org, Role.ADMIN)
    manager = await factory.user(org, Role.MANAGER)
    team = await client.post(
        "/api/v1/teams",
        json={"name": "West", "manager_id": str(manager.id)},
        headers=auth_headers(admin),
    )
    assert team.status_code == 201
    me = await client.get("/api/v1/auth/me", headers=auth_headers(manager))
    assert me.json()["team_id"] == team.json()["id"]
    # A manager only sees their own team.
    teams = await client.get("/api/v1/teams", headers=auth_headers(manager))
    assert [t["name"] for t in teams.json()] == ["West"]


async def test_duplicate_team_name_conflicts(client: AsyncClient, factory: UserFactory) -> None:
    org = await factory.org()
    admin = await factory.user(org, Role.ADMIN)
    await client.post("/api/v1/teams", json={"name": "West"}, headers=auth_headers(admin))
    again = await client.post("/api/v1/teams", json={"name": "West"}, headers=auth_headers(admin))
    assert again.status_code == 409


async def test_team_manager_must_have_manager_role(
    client: AsyncClient, factory: UserFactory
) -> None:
    org = await factory.org()
    admin = await factory.user(org, Role.ADMIN)
    rep = await factory.user(org)
    response = await client.post(
        "/api/v1/teams", json={"name": "T", "manager_id": str(rep.id)}, headers=auth_headers(admin)
    )
    assert response.status_code == 409


async def test_only_admin_manages_teams(client: AsyncClient, factory: UserFactory) -> None:
    org = await factory.org()
    manager = await factory.user(org, Role.MANAGER)
    response = await client.post(
        "/api/v1/teams", json={"name": "Mine"}, headers=auth_headers(manager)
    )
    assert response.status_code == 403

"""Role scoping and tenant isolation. Reps must never see other reps' data."""

from httpx import AsyncClient

from app.core.permissions import Role
from tests.conftest import UserFactory, auth_headers


async def _setup(client: AsyncClient, factory: UserFactory):  # type: ignore[no-untyped-def]
    org = await factory.org()
    admin = await factory.user(org, Role.ADMIN)
    manager = await factory.user(org, Role.MANAGER)
    team = await client.post(
        "/api/v1/teams",
        json={"name": "East", "manager_id": str(manager.id)},
        headers=auth_headers(admin),
    )
    team_id = team.json()["id"]
    rep_a = await factory.user(org, team_id=team_id)
    rep_b = await factory.user(org, team_id=team_id)
    outsider = await factory.user(org)  # no team
    return org, admin, manager, rep_a, rep_b, outsider


def _ids(response) -> set[str]:  # type: ignore[no-untyped-def]
    return {u["id"] for u in response.json()["items"]}


async def test_rep_sees_only_themselves(client: AsyncClient, factory: UserFactory) -> None:
    _, _, _, rep_a, rep_b, _ = await _setup(client, factory)
    listing = await client.get("/api/v1/users", headers=auth_headers(rep_a))
    assert _ids(listing) == {str(rep_a.id)}
    assert listing.json()["total"] == 1
    # Another rep's record looks like it doesn't exist.
    other = await client.get(f"/api/v1/users/{rep_b.id}", headers=auth_headers(rep_a))
    assert other.status_code == 404


async def test_manager_sees_their_team_only(client: AsyncClient, factory: UserFactory) -> None:
    _, _, manager, rep_a, rep_b, outsider = await _setup(client, factory)
    listing = await client.get("/api/v1/users", headers=auth_headers(manager))
    assert _ids(listing) == {str(manager.id), str(rep_a.id), str(rep_b.id)}
    hidden = await client.get(f"/api/v1/users/{outsider.id}", headers=auth_headers(manager))
    assert hidden.status_code == 404


async def test_admin_sees_whole_organization(client: AsyncClient, factory: UserFactory) -> None:
    _, admin, manager, rep_a, rep_b, outsider = await _setup(client, factory)
    listing = await client.get("/api/v1/users", headers=auth_headers(admin))
    assert _ids(listing) == {str(u.id) for u in (admin, manager, rep_a, rep_b, outsider)}


async def test_organizations_are_isolated(client: AsyncClient, factory: UserFactory) -> None:
    org_a, org_b = await factory.org("A"), await factory.org("B")
    admin_a = await factory.user(org_a, Role.ADMIN)
    user_b = await factory.user(org_b)
    listing = await client.get("/api/v1/users", headers=auth_headers(admin_a))
    assert str(user_b.id) not in _ids(listing)
    assert (
        await client.get(f"/api/v1/users/{user_b.id}", headers=auth_headers(admin_a))
    ).status_code == 404
    assert (
        await client.patch(
            f"/api/v1/users/{user_b.id}", json={"role": "admin"}, headers=auth_headers(admin_a)
        )
    ).status_code == 404


async def test_rep_can_rename_self_but_not_change_role(
    client: AsyncClient, factory: UserFactory
) -> None:
    org = await factory.org()
    rep = await factory.user(org)
    renamed = await client.patch(
        f"/api/v1/users/{rep.id}", json={"full_name": "Renamed"}, headers=auth_headers(rep)
    )
    assert renamed.status_code == 200
    assert renamed.json()["full_name"] == "Renamed"
    promote = await client.patch(
        f"/api/v1/users/{rep.id}", json={"role": "admin"}, headers=auth_headers(rep)
    )
    assert promote.status_code == 403


async def test_manager_cannot_edit_team_member(client: AsyncClient, factory: UserFactory) -> None:
    _, _, manager, rep_a, _, _ = await _setup(client, factory)
    response = await client.patch(
        f"/api/v1/users/{rep_a.id}", json={"full_name": "x"}, headers=auth_headers(manager)
    )
    assert response.status_code == 403


async def test_admin_cannot_demote_or_deactivate_self(
    client: AsyncClient, factory: UserFactory
) -> None:
    org = await factory.org()
    admin = await factory.user(org, Role.ADMIN)
    for body in ({"role": "sales_rep"}, {"is_active": False}):
        response = await client.patch(
            f"/api/v1/users/{admin.id}", json=body, headers=auth_headers(admin)
        )
        assert response.status_code == 409


async def test_role_change_takes_effect_immediately_and_is_audited(
    client: AsyncClient, factory: UserFactory
) -> None:
    org = await factory.org()
    admin = await factory.user(org, Role.ADMIN)
    rep = await factory.user(org)
    headers = auth_headers(rep)  # token minted while still a rep

    response = await client.patch(
        f"/api/v1/users/{rep.id}", json={"role": "admin"}, headers=auth_headers(admin)
    )
    assert response.status_code == 200
    # The old token still works, but permissions come from the database, not the token.
    assert (await client.get("/api/v1/audit-logs", headers=headers)).status_code == 200

    logs = await client.get(
        "/api/v1/audit-logs", params={"entity_type": "user"}, headers=auth_headers(admin)
    )
    entry = logs.json()["items"][0]
    assert entry["action"] == "user.updated"
    assert entry["actor_id"] == str(admin.id)
    assert entry["before"]["role"] == "sales_rep"
    assert entry["after"]["role"] == "admin"


async def test_audit_log_is_admin_only_and_never_stores_secrets(
    client: AsyncClient, factory: UserFactory
) -> None:
    registered = await client.post(
        "/api/v1/auth/register",
        json={
            "organization_name": "Org",
            "full_name": "A",
            "email": "a@example.com",
            "password": "a-very-long-password",
        },
    )
    admin_headers = {"Authorization": f"Bearer {registered.json()['access_token']}"}
    logs = await client.get("/api/v1/audit-logs", headers=admin_headers)
    assert logs.status_code == 200
    assert "a-very-long-password" not in logs.text
    assert {e["action"] for e in logs.json()["items"]} == {"organization.created"}

    org = await factory.org()
    for role in (Role.MANAGER, Role.SALES_REP):
        user = await factory.user(org, role)
        assert (
            await client.get("/api/v1/audit-logs", headers=auth_headers(user))
        ).status_code == 403


async def test_pagination_is_capped(client: AsyncClient, factory: UserFactory) -> None:
    org = await factory.org()
    admin = await factory.user(org, Role.ADMIN)
    response = await client.get("/api/v1/users?limit=1000", headers=auth_headers(admin))
    assert response.status_code == 422

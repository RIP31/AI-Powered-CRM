from httpx import AsyncClient

from tests.conftest import Org, UserFactory, auth_headers, make_org

H = auth_headers


async def _account(client: AsyncClient, user, **body):  # type: ignore[no-untyped-def]
    response = await client.post(
        "/api/v1/accounts", json={"name": "Globex", **body}, headers=H(user)
    )
    assert response.status_code == 201, response.text
    return response.json()


async def test_account_crud_and_audit(client: AsyncClient, acme: Org) -> None:
    created = await _account(client, acme.rep_a, industry="Software", annual_revenue="1250000.50")
    assert created["owner_id"] == str(acme.rep_a.id)
    assert created["annual_revenue"] == "1250000.50"

    updated = await client.patch(
        f"/api/v1/accounts/{created['id']}", json={"city": "Pune"}, headers=H(acme.rep_a)
    )
    assert updated.json()["city"] == "Pune"

    # Reps cannot delete; managers can, within their team.
    assert (
        await client.delete(f"/api/v1/accounts/{created['id']}", headers=H(acme.rep_a))
    ).status_code == 403
    assert (
        await client.delete(f"/api/v1/accounts/{created['id']}", headers=H(acme.manager))
    ).status_code == 204
    assert (
        await client.get(f"/api/v1/accounts/{created['id']}", headers=H(acme.admin))
    ).status_code == 404

    logs = await client.get(
        "/api/v1/audit-logs", params={"entity_type": "account"}, headers=H(acme.admin)
    )
    assert [e["action"] for e in logs.json()["items"]] == [
        "account.deleted",
        "account.updated",
        "account.created",
    ]


async def test_rep_cannot_see_other_reps_accounts(client: AsyncClient, acme: Org) -> None:
    mine = await _account(client, acme.rep_a, name="Mine")
    theirs = await _account(client, acme.rep_b, name="Theirs")
    outsider = await _account(client, acme.outsider, name="Outsider")

    listing = await client.get("/api/v1/accounts", headers=H(acme.rep_a))
    assert [a["name"] for a in listing.json()["items"]] == ["Mine"]
    assert (
        await client.get(f"/api/v1/accounts/{theirs['id']}", headers=H(acme.rep_a))
    ).status_code == 404
    assert (
        await client.patch(
            f"/api/v1/accounts/{theirs['id']}", json={"name": "x"}, headers=H(acme.rep_a)
        )
    ).status_code == 404

    manager_view = await client.get("/api/v1/accounts", headers=H(acme.manager))
    assert {a["name"] for a in manager_view.json()["items"]} == {"Mine", "Theirs"}
    admin_view = await client.get("/api/v1/accounts", headers=H(acme.admin))
    assert admin_view.json()["total"] == 3
    assert mine and outsider


async def test_organizations_cannot_see_each_other(
    client: AsyncClient, acme: Org, factory: UserFactory, session
) -> None:  # type: ignore[no-untyped-def]
    other = await make_org(factory, session, "Initech")
    theirs = await _account(client, other.admin, name="Initech internal")
    assert (await client.get("/api/v1/accounts", headers=H(acme.admin))).json()["total"] == 0
    assert (
        await client.get(f"/api/v1/accounts/{theirs['id']}", headers=H(acme.admin))
    ).status_code == 404
    # Linking to another org's account fails as if it didn't exist.
    contact = await client.post(
        "/api/v1/contacts",
        json={"first_name": "A", "last_name": "B", "account_id": theirs["id"]},
        headers=H(acme.admin),
    )
    assert contact.status_code == 404


async def test_search_sort_and_invalid_sort(client: AsyncClient, acme: Org) -> None:
    for name in ("Beta Corp", "alpha Industries", "Gamma"):
        await _account(client, acme.rep_a, name=name)
    found = await client.get("/api/v1/accounts", params={"q": "ALPHA"}, headers=H(acme.rep_a))
    assert [a["name"] for a in found.json()["items"]] == ["alpha Industries"]
    ordered = await client.get("/api/v1/accounts", params={"sort": "-name"}, headers=H(acme.rep_a))
    assert [a["name"] for a in ordered.json()["items"]] == [
        "Gamma",
        "Beta Corp",
        "alpha Industries",
    ]
    bad = await client.get("/api/v1/accounts", params={"sort": "password"}, headers=H(acme.rep_a))
    assert bad.status_code == 422


async def test_ownership_assignment_rules(client: AsyncClient, acme: Org) -> None:
    # A rep cannot create records owned by someone else.
    response = await client.post(
        "/api/v1/accounts",
        json={"name": "X", "owner_id": str(acme.rep_b.id)},
        headers=H(acme.rep_a),
    )
    assert response.status_code == 403
    # A manager can assign within the team, but not outside it.
    ok = await client.post(
        "/api/v1/accounts",
        json={"name": "Y", "owner_id": str(acme.rep_b.id)},
        headers=H(acme.manager),
    )
    assert ok.status_code == 201 and ok.json()["owner_id"] == str(acme.rep_b.id)
    outside = await client.post(
        "/api/v1/accounts",
        json={"name": "Z", "owner_id": str(acme.outsider.id)},
        headers=H(acme.manager),
    )
    assert outside.status_code == 404
    # An admin can assign to anyone in the organization.
    admin = await client.post(
        "/api/v1/accounts",
        json={"name": "W", "owner_id": str(acme.outsider.id)},
        headers=H(acme.admin),
    )
    assert admin.status_code == 201


async def test_contact_email_unique_per_org_case_insensitive(
    client: AsyncClient, acme: Org
) -> None:
    body = {"first_name": "Ann", "last_name": "Lee", "email": "Ann@Globex.com"}
    first = await client.post("/api/v1/contacts", json=body, headers=H(acme.rep_a))
    assert first.status_code == 201
    assert first.json()["email"] == "ann@globex.com"
    # Even another rep, who can't see the first contact, gets a conflict: duplicates are org-wide.
    dup = await client.post(
        "/api/v1/contacts", json={**body, "email": "ANN@globex.com"}, headers=H(acme.rep_b)
    )
    assert dup.status_code == 409
    # Once the original is deleted, the email can be used again.
    await client.delete(f"/api/v1/contacts/{first.json()['id']}", headers=H(acme.admin))
    again = await client.post("/api/v1/contacts", json=body, headers=H(acme.rep_b))
    assert again.status_code == 201


async def test_contact_cannot_link_to_invisible_account(client: AsyncClient, acme: Org) -> None:
    theirs = await _account(client, acme.rep_b)
    response = await client.post(
        "/api/v1/contacts",
        json={"first_name": "A", "last_name": "B", "account_id": theirs["id"]},
        headers=H(acme.rep_a),
    )
    assert response.status_code == 404


async def test_contact_filter_by_account_and_search(client: AsyncClient, acme: Org) -> None:
    account = await _account(client, acme.rep_a)
    for first, last in (("Ann", "Lee"), ("Bob", "Stone")):
        await client.post(
            "/api/v1/contacts",
            json={"first_name": first, "last_name": last, "account_id": account["id"]},
            headers=H(acme.rep_a),
        )
    await client.post(
        "/api/v1/contacts", json={"first_name": "Cy", "last_name": "Free"}, headers=H(acme.rep_a)
    )
    by_account = await client.get(
        "/api/v1/contacts", params={"account_id": account["id"]}, headers=H(acme.rep_a)
    )
    assert by_account.json()["total"] == 2
    search = await client.get("/api/v1/contacts", params={"q": "ann lee"}, headers=H(acme.rep_a))
    assert [c["last_name"] for c in search.json()["items"]] == ["Lee"]


async def test_timeline_shows_activities_logged_by_others(client: AsyncClient, acme: Org) -> None:
    contact = (
        await client.post(
            "/api/v1/contacts",
            json={"first_name": "Ann", "last_name": "Lee"},
            headers=H(acme.rep_a),
        )
    ).json()
    await client.post(
        "/api/v1/activities",
        json={
            "type": "call",
            "subject": "Intro call",
            "contact_id": contact["id"],
            "occurred_at": "2026-12-01T10:00:00Z",
        },
        headers=H(acme.manager),
    )
    await client.post(
        "/api/v1/activities",
        json={
            "type": "email",
            "subject": "Follow-up",
            "contact_id": contact["id"],
            "occurred_at": "2026-12-02T10:00:00Z",
        },
        headers=H(acme.rep_a),
    )
    timeline = await client.get(f"/api/v1/contacts/{contact['id']}/timeline", headers=H(acme.rep_a))
    assert [a["subject"] for a in timeline.json()["items"]] == ["Follow-up", "Intro call"]
    # rep_b can't see the contact, so can't see its timeline either.
    assert (
        await client.get(f"/api/v1/contacts/{contact['id']}/timeline", headers=H(acme.rep_b))
    ).status_code == 404

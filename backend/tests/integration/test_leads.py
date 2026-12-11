from httpx import AsyncClient
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.accounts.models import Account
from app.modules.contacts.models import Contact
from app.modules.deals.models import Deal
from tests.conftest import Org, auth_headers

H = auth_headers
LEAD = {
    "first_name": "Priya",
    "last_name": "Shah",
    "email": "priya@initech.io",
    "company_name": "Initech",
    "source": "website",
    "priority": "high",
    "estimated_value": "12000.00",
}


async def _lead(client: AsyncClient, user, **overrides):  # type: ignore[no-untyped-def]
    response = await client.post("/api/v1/leads", json={**LEAD, **overrides}, headers=H(user))
    assert response.status_code == 201, response.text
    return response.json()


async def _count(session: AsyncSession, model) -> int:  # type: ignore[no-untyped-def]
    return await session.scalar(select(func.count()).select_from(model)) or 0


async def test_create_filter_and_cannot_set_converted_directly(
    client: AsyncClient, acme: Org
) -> None:
    lead = await _lead(client, acme.rep_a)
    assert lead["status"] == "new" and lead["owner_id"] == str(acme.rep_a.id)
    await _lead(client, acme.rep_a, email="b@x.io", status="qualified")

    qualified = await client.get(
        "/api/v1/leads", params={"status": "qualified"}, headers=H(acme.rep_a)
    )
    assert qualified.json()["total"] == 1
    bad = await client.post(
        "/api/v1/leads", json={**LEAD, "status": "converted"}, headers=H(acme.rep_a)
    )
    assert bad.status_code == 422
    patch = await client.patch(
        f"/api/v1/leads/{lead['id']}", json={"status": "converted"}, headers=H(acme.rep_a)
    )
    assert patch.status_code == 422


async def test_assignment_rules(client: AsyncClient, acme: Org) -> None:
    lead = await _lead(client, acme.manager)
    rep_try = await client.post(
        f"/api/v1/leads/{lead['id']}/assign",
        json={"owner_id": str(acme.rep_b.id)},
        headers=H(acme.rep_a),
    )
    assert rep_try.status_code == 403

    assigned = await client.post(
        f"/api/v1/leads/{lead['id']}/assign",
        json={"owner_id": str(acme.rep_a.id)},
        headers=H(acme.manager),
    )
    assert assigned.status_code == 200
    assert (
        await client.get(f"/api/v1/leads/{lead['id']}", headers=H(acme.rep_a))
    ).status_code == 200

    outside = await client.post(
        f"/api/v1/leads/{lead['id']}/assign",
        json={"owner_id": str(acme.outsider.id)},
        headers=H(acme.manager),
    )
    assert outside.status_code == 404


async def test_convert_creates_account_contact_and_deal(client: AsyncClient, acme: Org) -> None:
    lead = await _lead(client, acme.rep_a)
    await client.post(
        "/api/v1/activities",
        json={"type": "call", "subject": "Discovery", "lead_id": lead["id"]},
        headers=H(acme.rep_a),
    )

    response = await client.post(
        f"/api/v1/leads/{lead['id']}/convert", json={}, headers=H(acme.rep_a)
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["lead"]["status"] == "converted"
    assert body["lead"]["converted_at"] is not None

    account = (
        await client.get(f"/api/v1/accounts/{body['account_id']}", headers=H(acme.rep_a))
    ).json()
    assert account["name"] == "Initech"
    contact = (
        await client.get(f"/api/v1/contacts/{body['contact_id']}", headers=H(acme.rep_a))
    ).json()
    assert contact["email"] == "priya@initech.io"
    assert contact["account_id"] == body["account_id"]
    deal = (await client.get(f"/api/v1/deals/{body['deal_id']}", headers=H(acme.rep_a))).json()
    assert deal["amount"] == "12000.00"
    assert deal["contact_id"] == body["contact_id"]
    assert deal["owner_id"] == str(acme.rep_a.id)

    # The lead's activity history follows the customer to the new contact.
    timeline = await client.get(
        f"/api/v1/contacts/{body['contact_id']}/timeline", headers=H(acme.rep_a)
    )
    assert [a["subject"] for a in timeline.json()["items"]] == ["Discovery"]

    again = await client.post(f"/api/v1/leads/{lead['id']}/convert", json={}, headers=H(acme.rep_a))
    assert again.status_code == 409
    edit = await client.patch(
        f"/api/v1/leads/{lead['id']}", json={"notes": "x"}, headers=H(acme.rep_a)
    )
    assert edit.status_code == 409


async def test_failed_conversion_rolls_back_everything(
    client: AsyncClient, acme: Org, session: AsyncSession
) -> None:
    lead = await _lead(client, acme.rep_a)
    # Headers built up front: the rollback expires every object in the shared test session.
    headers = H(acme.rep_a)
    response = await client.post(
        f"/api/v1/leads/{lead['id']}/convert",
        json={"pipeline_id": "00000000-0000-0000-0000-000000000000"},
        headers=headers,
    )
    # The account and contact are created before the deal step fails...
    assert response.status_code == 404
    # ...and none of it survives.
    assert await _count(session, Account) == 0
    assert await _count(session, Contact) == 0
    assert await _count(session, Deal) == 0
    still_open = await client.get(f"/api/v1/leads/{lead['id']}", headers=headers)
    assert still_open.json()["status"] == "new"


async def test_conversion_conflict_on_existing_contact_email_rolls_back(
    client: AsyncClient, acme: Org, session: AsyncSession
) -> None:
    await client.post(
        "/api/v1/contacts",
        json={"first_name": "P", "last_name": "S", "email": LEAD["email"]},
        headers=H(acme.rep_b),
    )
    lead = await _lead(client, acme.rep_a)
    response = await client.post(
        f"/api/v1/leads/{lead['id']}/convert", json={}, headers=H(acme.rep_a)
    )
    assert response.status_code == 409
    assert await _count(session, Account) == 0


async def test_convert_options(client: AsyncClient, acme: Org) -> None:
    account = (
        await client.post("/api/v1/accounts", json={"name": "Existing"}, headers=H(acme.rep_a))
    ).json()
    lead = await _lead(client, acme.rep_a)
    body = (
        await client.post(
            f"/api/v1/leads/{lead['id']}/convert",
            json={"account_id": account["id"], "create_deal": False},
            headers=H(acme.rep_a),
        )
    ).json()
    assert body["account_id"] == account["id"]
    assert body["deal_id"] is None

    no_company = await _lead(client, acme.rep_a, email="solo@x.io", company_name=None)
    solo = (
        await client.post(
            f"/api/v1/leads/{no_company['id']}/convert", json={}, headers=H(acme.rep_a)
        )
    ).json()
    assert solo["account_id"] is None
    assert solo["deal_id"] is not None


async def test_unqualified_lead_cannot_be_converted(client: AsyncClient, acme: Org) -> None:
    lead = await _lead(client, acme.rep_a, status="unqualified")
    response = await client.post(
        f"/api/v1/leads/{lead['id']}/convert", json={}, headers=H(acme.rep_a)
    )
    assert response.status_code == 409


async def test_rep_cannot_convert_another_reps_lead(client: AsyncClient, acme: Org) -> None:
    lead = await _lead(client, acme.rep_b)
    response = await client.post(
        f"/api/v1/leads/{lead['id']}/convert", json={}, headers=H(acme.rep_a)
    )
    assert response.status_code == 404

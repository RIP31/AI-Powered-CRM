import re
from datetime import UTC, datetime, timedelta

from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.mail.models import EmailMessage
from app.modules.tasks.service import dispatch_due_reminders
from tests.conftest import Org, auth_headers

H = auth_headers


async def _emails(session: AsyncSession, kind: str) -> list[EmailMessage]:
    rows = await session.scalars(
        select(EmailMessage).where(EmailMessage.kind == kind).order_by(EmailMessage.created_at)
    )
    return list(rows)


# --- Invitations ---------------------------------------------------------------------------


async def test_invitation_is_emailed_with_a_working_link(
    client: AsyncClient, session: AsyncSession, acme: Org
) -> None:
    created = await client.post(
        "/api/v1/users/invitations",
        json={"email": "new.rep@example.com", "role": "sales_rep"},
        headers=H(acme.admin),
    )
    assert created.status_code == 201
    (email,) = await _emails(session, "invitation")
    assert email.to_address == "new.rep@example.com"
    assert email.reply_to == acme.admin.email
    assert email.sensitive is True
    assert "Acme" in email.subject and "sales rep" in email.body
    match = re.search(r"/accept-invitation\?token=(\S+)", email.body)
    assert match and match.group(1) == created.json()["token"]


# --- Task reminders ------------------------------------------------------------------------


async def _task_due_soon(client: AsyncClient, user, title: str) -> None:  # type: ignore[no-untyped-def]
    due = (datetime.now(UTC) + timedelta(minutes=30)).isoformat()
    r = await client.post("/api/v1/tasks", json={"title": title, "due_at": due}, headers=H(user))
    assert r.status_code == 201, r.text


async def test_reminders_are_emailed_unless_turned_off(
    client: AsyncClient, session: AsyncSession, acme: Org
) -> None:
    off = await client.patch(
        f"/api/v1/users/{acme.rep_b.id}",
        json={"email_task_reminders": False},
        headers=H(acme.rep_b),
    )
    assert off.status_code == 200 and off.json()["email_task_reminders"] is False
    await _task_due_soon(client, acme.rep_a, "Send proposal")
    await _task_due_soon(client, acme.rep_b, "Call Priya")

    later = datetime.now(UTC) + timedelta(hours=1)
    assert await dispatch_due_reminders(session, later) == 2
    (email,) = await _emails(session, "task_reminder")
    assert email.to_address == acme.rep_a.email
    assert email.subject == "Reminder: Send proposal"
    assert "/tasks" in email.body and "/settings" in email.body
    # Both still get the in-app notification.
    for user in (acme.rep_a, acme.rep_b):
        notes = (await client.get("/api/v1/notifications", headers=H(user))).json()["items"]
        assert [n["kind"] for n in notes].count("task_reminder") == 1


async def test_only_the_user_changes_their_email_preference(client: AsyncClient, acme: Org) -> None:
    by_admin = await client.patch(
        f"/api/v1/users/{acme.rep_a.id}",
        json={"email_task_reminders": False},
        headers=H(acme.admin),
    )
    assert by_admin.status_code == 403
    me = await client.get("/api/v1/auth/me", headers=H(acme.rep_a))
    assert me.json()["email_task_reminders"] is True


# --- Sending a (drafted) email to a record --------------------------------------------------


async def _lead(client: AsyncClient, user, email: str | None) -> str:  # type: ignore[no-untyped-def]
    body = {"first_name": "Priya", "last_name": "Shah", "company_name": "Northwind"}
    if email:
        body["email"] = email
    r = await client.post("/api/v1/leads", json=body, headers=H(user))
    assert r.status_code == 201, r.text
    return r.json()["id"]  # type: ignore[no-any-return]


async def test_send_email_to_a_lead_logs_an_activity(
    client: AsyncClient, session: AsyncSession, acme: Org
) -> None:
    lead_id = await _lead(client, acme.rep_a, "priya@northwind.example")
    recipient = await client.get(
        "/api/v1/email/recipient",
        params={"entity_type": "lead", "entity_id": lead_id},
        headers=H(acme.rep_a),
    )
    assert recipient.json() == {"email": "priya@northwind.example"}

    sent = await client.post(
        "/api/v1/email/send",
        json={
            "entity_type": "lead",
            "entity_id": lead_id,
            "subject": "Quick follow-up",
            "body": "Hi Priya,\n\nThanks for your time today.",
        },
        headers=H(acme.rep_a),
    )
    assert sent.status_code == 202, sent.text
    assert sent.json()["to_address"] == "priya@northwind.example"
    assert sent.json()["status"] == "queued"

    (email,) = await _emails(session, "outreach")
    assert email.reply_to == acme.rep_a.email
    assert email.created_by_id == acme.rep_a.id

    activities = await client.get(f"/api/v1/leads/{lead_id}/timeline", headers=H(acme.rep_a))
    (activity,) = activities.json()["items"]
    assert activity["id"] == sent.json()["activity_id"]
    assert activity["type"] == "email"
    assert activity["subject"] == "Quick follow-up"
    assert activity["body"].startswith("Sent to priya@northwind.example.")


async def test_send_email_to_a_deal_uses_its_contact(
    client: AsyncClient, session: AsyncSession, acme: Org
) -> None:
    contact = await client.post(
        "/api/v1/contacts",
        json={"first_name": "Lee", "last_name": "Wong", "email": "lee@globex.example"},
        headers=H(acme.rep_a),
    )
    deal = await client.post(
        "/api/v1/deals",
        json={"name": "Globex renewal", "amount": "5000", "contact_id": contact.json()["id"]},
        headers=H(acme.rep_a),
    )
    assert deal.status_code == 201, deal.text
    sent = await client.post(
        "/api/v1/email/send",
        json={"entity_type": "deal", "entity_id": deal.json()["id"], "subject": "Hi", "body": "B"},
        headers=H(acme.rep_a),
    )
    assert sent.status_code == 202, sent.text
    assert sent.json()["to_address"] == "lee@globex.example"


async def test_cannot_send_without_an_address_or_to_hidden_records(
    client: AsyncClient, session: AsyncSession, acme: Org
) -> None:
    no_email = await _lead(client, acme.rep_a, None)
    payload = {"entity_type": "lead", "subject": "Hi", "body": "Body"}
    missing = await client.post(
        "/api/v1/email/send", json={**payload, "entity_id": no_email}, headers=H(acme.rep_a)
    )
    assert missing.status_code == 400
    assert "no email address" in missing.json()["detail"]

    # rep_b can't see rep_a's lead.
    hidden = await _lead(client, acme.rep_a, "x@northwind.example")
    blocked = await client.post(
        "/api/v1/email/send", json={**payload, "entity_id": hidden}, headers=H(acme.outsider)
    )
    assert blocked.status_code == 404
    assert await _emails(session, "outreach") == []


async def test_request_cannot_choose_the_recipient(
    client: AsyncClient, session: AsyncSession, acme: Org
) -> None:
    lead_id = await _lead(client, acme.rep_a, "priya@northwind.example")
    sent = await client.post(
        "/api/v1/email/send",
        json={
            "entity_type": "lead",
            "entity_id": lead_id,
            "subject": "Hi",
            "body": "Body",
            "to": "someone-else@example.com",
        },
        headers=H(acme.rep_a),
    )
    assert sent.status_code == 202
    assert sent.json()["to_address"] == "priya@northwind.example"

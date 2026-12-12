from datetime import UTC, datetime, timedelta

from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.mail.models import EmailMessage, EmailStatus
from app.modules.mail.senders import EmailSendError, OutgoingEmail
from app.modules.mail.service import REDACTED_BODY, deliver_pending, queue_email
from tests.conftest import Org, UserFactory, auth_headers, make_org


class RecordingSender:
    name = "recording"

    def __init__(self, error: Exception | None = None) -> None:
        self.sent: list[OutgoingEmail] = []
        self.error = error

    def send(self, email: OutgoingEmail) -> None:
        if self.error is not None:
            raise self.error
        self.sent.append(email)


def _queue(session: AsyncSession, acme: Org, **overrides: object) -> EmailMessage:
    values: dict[str, object] = {
        "organization_id": acme.org.id,
        "to": "lead@example.com",
        "subject": "Hello",
        "body": "Body",
        "kind": "test",
        **overrides,
    }
    return queue_email(session, **values)  # type: ignore[arg-type]


async def test_queued_email_is_delivered_once(session: AsyncSession, acme: Org) -> None:
    message = _queue(session, acme, reply_to="rep@acme.test")
    await session.commit()
    sender = RecordingSender()

    assert await deliver_pending(session, sender) == 1
    assert await deliver_pending(session, sender) == 0
    assert [(e.to, e.reply_to) for e in sender.sent] == [("lead@example.com", "rep@acme.test")]
    await session.refresh(message)
    assert message.status == EmailStatus.SENT
    assert message.attempts == 1
    assert message.sent_at is not None


async def test_subject_cannot_inject_headers(session: AsyncSession, acme: Org) -> None:
    message = _queue(session, acme, subject="Hi\r\nBcc: victim@example.com")
    assert message.subject == "Hi Bcc: victim@example.com"


async def test_transient_failure_is_retried_with_backoff(session: AsyncSession, acme: Org) -> None:
    message = _queue(session, acme)
    await session.commit()
    now = datetime.now(UTC)

    failing = RecordingSender(EmailSendError("Could not reach the SMTP server"))
    assert await deliver_pending(session, failing, now=now) == 0
    await session.refresh(message)
    assert message.status == EmailStatus.QUEUED
    assert message.attempts == 1
    assert message.last_error == "Could not reach the SMTP server"
    assert message.next_attempt_at == now + timedelta(minutes=1)

    # Not due yet: nothing is sent before the backoff has passed.
    working = RecordingSender()
    assert await deliver_pending(session, working, now=now + timedelta(seconds=30)) == 0
    assert await deliver_pending(session, working, now=now + timedelta(minutes=2)) == 1
    await session.refresh(message)
    assert message.status == EmailStatus.SENT
    assert message.last_error is None


async def test_gives_up_after_max_attempts(session: AsyncSession, acme: Org) -> None:
    message = _queue(session, acme)
    await session.commit()
    failing = RecordingSender(RuntimeError("boom"))
    later = datetime.now(UTC)
    for _ in range(5):
        await deliver_pending(session, failing, now=later)
        later += timedelta(hours=1)
    await session.refresh(message)
    assert message.status == EmailStatus.FAILED
    assert message.attempts == 5
    assert message.last_error == "boom"


async def test_permanent_failure_is_not_retried(session: AsyncSession, acme: Org) -> None:
    message = _queue(session, acme)
    await session.commit()
    error = EmailSendError("SMTP server refused the recipient", permanent=True)
    await deliver_pending(session, RecordingSender(error))
    await session.refresh(message)
    assert message.status == EmailStatus.FAILED
    assert message.attempts == 1


async def test_sensitive_body_is_wiped_after_delivery(session: AsyncSession, acme: Org) -> None:
    message = _queue(session, acme, body="Reset: https://crm/reset?token=secret", sensitive=True)
    await session.commit()
    sender = RecordingSender()
    await deliver_pending(session, sender)
    assert "token=secret" in sender.sent[0].body
    await session.refresh(message)
    assert message.body == REDACTED_BODY


async def test_admin_sends_test_email_and_sees_status(
    client: AsyncClient, session: AsyncSession, acme: Org
) -> None:
    queued = await client.post("/api/v1/email/test", headers=auth_headers(acme.admin))
    assert queued.status_code == 202
    assert queued.json()["status"] == "queued"
    assert queued.json()["to_address"] == acme.admin.email

    await deliver_pending(session, RecordingSender())
    listed = await client.get("/api/v1/email/messages", headers=auth_headers(acme.admin))
    assert listed.status_code == 200
    (item,) = listed.json()["items"]
    assert item["status"] == "sent"
    assert "body" not in item


async def test_email_admin_endpoints_are_admin_only(client: AsyncClient, acme: Org) -> None:
    for user in (acme.manager, acme.rep_a):
        headers = auth_headers(user)
        assert (await client.post("/api/v1/email/test", headers=headers)).status_code == 403
        assert (await client.get("/api/v1/email/messages", headers=headers)).status_code == 403
        assert (await client.get("/api/v1/email/settings", headers=headers)).status_code == 403


async def test_email_settings_never_expose_the_password(client: AsyncClient, acme: Org) -> None:
    response = await client.get("/api/v1/email/settings", headers=auth_headers(acme.admin))
    assert response.status_code == 200
    assert response.json()["backend"] == "console"
    assert "password" not in response.text.lower()


async def test_messages_are_scoped_to_the_organization(
    client: AsyncClient, session: AsyncSession, acme: Org, factory: UserFactory
) -> None:
    other = await make_org(factory, session, "Globex")
    _queue(session, other)
    await session.commit()
    listed = await client.get("/api/v1/email/messages", headers=auth_headers(acme.admin))
    assert listed.json()["total"] == 0
    rows = (await session.scalars(select(EmailMessage))).all()
    assert len(rows) == 1


def test_celery_schedule_runs_email_delivery() -> None:
    from app.workers.celery_app import celery_app
    from app.workers.jobs import deliver_emails

    entry = celery_app.conf.beat_schedule["deliver-queued-emails"]
    assert entry["task"] == deliver_emails.name
    assert deliver_emails.name in celery_app.tasks

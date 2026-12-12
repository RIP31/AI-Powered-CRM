"""Queueing and delivering outgoing email (a transactional outbox).

Callers add an `EmailMessage` row with `queue_email` inside their own transaction and call
`request_delivery()` after committing. The worker's `deliver_pending` sends queued rows and
retries failures with backoff. A periodic job also runs it, so an email whose wake-up call was
lost (Redis restarted, worker down) still goes out on the next poll.
"""

import asyncio
import logging
import time
import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.modules.mail.models import EmailMessage, EmailStatus
from app.modules.mail.senders import EmailSender, EmailSendError, OutgoingEmail, get_sender
from app.shared.crud import paginate

logger = logging.getLogger("app.mail")

# Wait before attempt 2, 3, 4, ...; the last value repeats.
RETRY_DELAYS = (timedelta(minutes=1), timedelta(minutes=5), timedelta(minutes=30))
REDACTED_BODY = "[removed after delivery: this email contained a private link]"
# Stop claiming new emails after this long so one job run stays inside Celery's time limit.
DELIVERY_TIME_BUDGET_SECONDS = 120


def queue_email(
    session: AsyncSession,
    *,
    organization_id: uuid.UUID,
    to: str,
    subject: str,
    body: str,
    kind: str,
    reply_to: str | None = None,
    sensitive: bool = False,
    created_by_id: uuid.UUID | None = None,
) -> EmailMessage:
    message = EmailMessage(
        organization_id=organization_id,
        kind=kind,
        to_address=to,
        reply_to=reply_to,
        # Header injection guard: a subject can never span lines.
        subject=" ".join(subject.split())[:300],
        body=body,
        sensitive=sensitive,
        status=EmailStatus.QUEUED,
        attempts=0,
        next_attempt_at=datetime.now(UTC),
        created_by_id=created_by_id,
    )
    session.add(message)
    return message


def request_delivery() -> None:
    """Wake the worker now instead of waiting for the next poll. Call after committing.

    Best effort: if Redis is unreachable the periodic job still delivers the email.
    """
    if get_settings().environment == "test":
        return
    try:
        from app.workers.celery_app import celery_app

        celery_app.send_task("app.workers.jobs.deliver_emails")
    except Exception:  # noqa: BLE001 - the poll is the fallback; never fail the request
        logger.warning("could not enqueue email delivery; the periodic job will send it")


def _retry_delay(attempts: int) -> timedelta:
    return RETRY_DELAYS[min(attempts - 1, len(RETRY_DELAYS) - 1)]


async def _claim_next(session: AsyncSession, now: datetime) -> EmailMessage | None:
    # SKIP LOCKED: several workers can deliver at once without sending an email twice.
    return (
        await session.scalars(
            select(EmailMessage)
            .where(EmailMessage.status == EmailStatus.QUEUED, EmailMessage.next_attempt_at <= now)
            .order_by(EmailMessage.next_attempt_at)
            .limit(1)
            .with_for_update(skip_locked=True)
        )
    ).first()


async def deliver_pending(
    session: AsyncSession,
    sender: EmailSender | None = None,
    *,
    now: datetime | None = None,
    limit: int = 50,
) -> int:
    """Send queued emails that are due, one row per transaction. Returns how many were sent."""
    settings = get_settings()
    sender = sender or get_sender(settings)
    started = time.monotonic()
    sent = 0
    for _ in range(limit):
        if time.monotonic() - started > DELIVERY_TIME_BUDGET_SECONDS:
            break
        current = now or datetime.now(UTC)
        message = await _claim_next(session, current)
        if message is None:
            break
        outgoing = OutgoingEmail(
            to=message.to_address,
            subject=message.subject,
            body=message.body,
            reply_to=message.reply_to,
            sensitive=message.sensitive,
        )
        message.attempts += 1
        try:
            await asyncio.to_thread(sender.send, outgoing)
        except Exception as exc:  # noqa: BLE001 - any failure is recorded on the row, never lost
            permanent = isinstance(exc, EmailSendError) and exc.permanent
            message.last_error = (str(exc) or type(exc).__name__)[:500]
            if permanent or message.attempts >= settings.email_max_attempts:
                message.status = EmailStatus.FAILED
            else:
                message.next_attempt_at = current + _retry_delay(message.attempts)
            logger.warning(
                "email delivery failed",
                extra={
                    "extra_fields": {
                        "email_id": str(message.id),
                        "attempt": message.attempts,
                        "status": message.status.value,
                        "error": message.last_error,
                    }
                },
            )
        else:
            message.status = EmailStatus.SENT
            message.sent_at = datetime.now(UTC)
            message.last_error = None
            sent += 1
        if message.status != EmailStatus.QUEUED and message.sensitive:
            message.body = REDACTED_BODY
        await session.commit()
    return sent


async def list_messages(
    session: AsyncSession,
    organization_id: uuid.UUID,
    *,
    status: EmailStatus | None,
    limit: int,
    offset: int,
) -> tuple[list[EmailMessage], int]:
    query = select(EmailMessage).where(EmailMessage.organization_id == organization_id)
    if status is not None:
        query = query.where(EmailMessage.status == status)
    return await paginate(session, query.order_by(EmailMessage.created_at.desc()), limit, offset)

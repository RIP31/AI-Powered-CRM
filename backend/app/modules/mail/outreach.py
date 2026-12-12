"""Sending an email to the person behind a lead, contact or deal (e.g. an edited AI draft).

The recipient always comes from the record, never from the request, so the CRM can't be used
to send mail to arbitrary addresses. Replies go to the sender (Reply-To), and the email is
logged as an activity on the record in the same transaction.
"""

import uuid
from typing import Literal

from sqlalchemy.ext.asyncio import AsyncSession

from app.core import rate_limit
from app.core.config import get_settings
from app.core.exceptions import AppError
from app.modules.activities.models import ActivityType
from app.modules.activities.schemas import ActivityCreate
from app.modules.activities.service import create_activity
from app.modules.audit import service as audit
from app.modules.contacts.models import Contact
from app.modules.deals.models import Deal
from app.modules.leads.models import Lead
from app.modules.mail import service as mail
from app.modules.mail.models import EmailMessage
from app.modules.users.models import User
from app.shared.crud import get_scoped

EntityType = Literal["lead", "contact", "deal"]


async def recipient_for(
    session: AsyncSession, actor: User, entity_type: EntityType, entity_id: uuid.UUID
) -> str | None:
    """The record's email address (a deal uses its contact's). 404 if the actor can't see it."""
    if entity_type == "lead":
        return (await get_scoped(session, Lead, actor, entity_id)).email
    if entity_type == "contact":
        return (await get_scoped(session, Contact, actor, entity_id)).email
    deal = await get_scoped(session, Deal, actor, entity_id)
    if deal.contact_id is None:
        return None
    contact = await session.get(Contact, deal.contact_id)
    return contact.email if contact and contact.deleted_at is None else None


async def send_to_record(
    session: AsyncSession,
    actor: User,
    *,
    entity_type: EntityType,
    entity_id: uuid.UUID,
    subject: str,
    body: str,
) -> tuple[EmailMessage, uuid.UUID]:
    to = await recipient_for(session, actor, entity_type, entity_id)
    if not to:
        raise AppError("This record has no email address. Add one, then send.")
    limit = get_settings().emails_per_user_per_hour
    await rate_limit.enforce(
        f"email:send:{actor.id}",
        limit,
        3600,
        f"You've sent {limit} emails this hour. Try again later.",
    )
    message = mail.queue_email(
        session,
        organization_id=actor.organization_id,
        to=to,
        subject=subject,
        body=body,
        kind="outreach",
        reply_to=actor.email,
        created_by_id=actor.id,
    )
    await session.flush()
    audit.record(
        session,
        organization_id=actor.organization_id,
        actor_id=actor.id,
        action="email.sent",
        entity_type=entity_type,
        entity_id=entity_id,
        after={"email_id": str(message.id), "to": to},
    )
    # create_activity commits, which also commits the queued email and the audit entry.
    activity = await create_activity(
        session,
        actor,
        ActivityCreate(
            type=ActivityType.EMAIL,
            subject=message.subject[:200],
            body=f"Sent to {to}.\n\n{body}",
            **{f"{entity_type}_id": entity_id},
        ),
    )
    mail.request_delivery()
    return message, activity.id

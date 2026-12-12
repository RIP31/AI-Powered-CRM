import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, status

from app.core.config import get_settings
from app.core.deps import CurrentUser, SessionDep, require_permission
from app.core.permissions import Permission
from app.modules.mail import outreach, service
from app.modules.mail.models import EmailStatus
from app.modules.mail.schemas import (
    EmailMessageOut,
    EmailSettingsOut,
    RecipientOut,
    SendToRecordOut,
    SendToRecordRequest,
)
from app.modules.users.models import User
from app.shared.schemas import Page, PageParams

router = APIRouter(prefix="/email", tags=["email"])

CanManage = Annotated[User, Depends(require_permission(Permission.EMAIL_MANAGE))]


@router.get("/settings", response_model=EmailSettingsOut)
async def email_settings(_: CanManage) -> EmailSettingsOut:
    s = get_settings()
    smtp = s.email_backend == "smtp"
    return EmailSettingsOut(
        backend=s.email_backend,
        from_address=s.email_from,
        smtp_host=s.smtp_host if smtp else None,
        smtp_port=s.smtp_port if smtp else None,
        smtp_security=s.smtp_security if smtp else None,
        app_base_url=s.app_base_url,
    )


@router.post("/test", response_model=EmailMessageOut, status_code=status.HTTP_202_ACCEPTED)
async def send_test_email(actor: CanManage, session: SessionDep) -> EmailMessageOut:
    """Queue a test email to the caller's own address, to check the mail settings."""
    s = get_settings()
    message = service.queue_email(
        session,
        organization_id=actor.organization_id,
        to=actor.email,
        subject=f"Test email from {s.app_name}",
        body=(
            f"Hi {actor.full_name},\n\n"
            f"This is a test email from {s.app_name}. If you can read it, outgoing email "
            f"is set up correctly (backend: {s.email_backend}).\n"
        ),
        kind="test",
        created_by_id=actor.id,
    )
    await session.commit()
    service.request_delivery()
    return EmailMessageOut.model_validate(message)


@router.get("/messages", response_model=Page[EmailMessageOut])
async def list_email_messages(
    actor: CanManage,
    session: SessionDep,
    page: Annotated[PageParams, Depends()],
    status: EmailStatus | None = None,
) -> Page[EmailMessageOut]:
    """Recent outgoing emails and their delivery status (bodies are never returned)."""
    rows, total = await service.list_messages(
        session, actor.organization_id, status=status, limit=page.limit, offset=page.offset
    )
    return Page(
        items=[EmailMessageOut.model_validate(r) for r in rows],
        total=total,
        limit=page.limit,
        offset=page.offset,
    )


@router.get("/recipient", response_model=RecipientOut)
async def record_recipient(
    entity_type: outreach.EntityType,
    entity_id: uuid.UUID,
    actor: CurrentUser,
    session: SessionDep,
) -> RecipientOut:
    """Who an email about this lead, contact or deal would go to (null if it has no email)."""
    return RecipientOut(email=await outreach.recipient_for(session, actor, entity_type, entity_id))


@router.post("/send", response_model=SendToRecordOut, status_code=status.HTTP_202_ACCEPTED)
async def send_to_record(
    data: SendToRecordRequest, actor: CurrentUser, session: SessionDep
) -> SendToRecordOut:
    """Email the person behind a lead, contact or deal you can see, and log it as an activity.

    The recipient is the record's own email address; replies go to you (Reply-To).
    """
    message, activity_id = await outreach.send_to_record(
        session,
        actor,
        entity_type=data.entity_type,
        entity_id=data.entity_id,
        subject=data.subject,
        body=data.body,
    )
    return SendToRecordOut(
        email_id=message.id,
        to_address=message.to_address,
        status=message.status,
        activity_id=activity_id,
    )

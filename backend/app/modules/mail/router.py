from typing import Annotated

from fastapi import APIRouter, Depends, status

from app.core.config import get_settings
from app.core.deps import SessionDep, require_permission
from app.core.permissions import Permission
from app.modules.mail import service
from app.modules.mail.models import EmailStatus
from app.modules.mail.schemas import EmailMessageOut, EmailSettingsOut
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

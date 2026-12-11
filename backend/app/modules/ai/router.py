import uuid
from typing import Literal

from fastapi import APIRouter
from pydantic import BaseModel, Field

from app.core.config import get_settings
from app.core.deps import CurrentUser, SessionDep
from app.modules.ai import service
from app.modules.ai.providers import get_provider

router = APIRouter(prefix="/ai", tags=["ai"])

Purpose = Literal["intro", "follow_up", "meeting_request", "proposal", "re_engage"]
Tone = Literal["friendly", "formal", "concise"]


class EmailDraftRequest(BaseModel):
    entity_type: Literal["lead", "contact", "deal"]
    entity_id: uuid.UUID
    purpose: Purpose = "follow_up"
    tone: Tone = "friendly"
    instructions: str | None = Field(default=None, max_length=1000)


class EmailDraftOut(BaseModel):
    subject: str
    body: str
    provider: str
    model: str


class AIStatus(BaseModel):
    provider: str
    model: str
    drafts_per_hour: int


@router.get("/status", response_model=AIStatus)
async def ai_status(_: CurrentUser) -> AIStatus:
    """Which provider drafts emails, so the UI can say "offline template" vs a real model."""
    provider = get_provider()
    return AIStatus(
        provider=provider.name,
        model=provider.model,
        drafts_per_hour=get_settings().ai_drafts_per_hour,
    )


@router.post("/email-drafts", response_model=EmailDraftOut)
async def create_email_draft(
    data: EmailDraftRequest, actor: CurrentUser, session: SessionDep
) -> EmailDraftOut:
    """Draft (never send) an email for a lead, contact or deal you can see."""
    result = await service.draft_email(
        session,
        actor,
        entity_type=data.entity_type,
        entity_id=data.entity_id,
        purpose=data.purpose,
        tone=data.tone,
        instructions=data.instructions,
    )
    return EmailDraftOut(
        subject=result.draft.subject,
        body=result.draft.body,
        provider=result.provider,
        model=result.model,
    )

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

from app.modules.mail.models import EmailStatus
from app.shared.schemas import ORMModel


class EmailSettingsOut(ORMModel):
    """What the app is configured to do with email. Never includes the SMTP password."""

    backend: Literal["console", "smtp"]
    from_address: str
    smtp_host: str | None
    smtp_port: int | None
    smtp_security: str | None
    app_base_url: str


class SendToRecordRequest(BaseModel):
    entity_type: Literal["lead", "contact", "deal"]
    entity_id: uuid.UUID
    subject: str = Field(min_length=1, max_length=200)
    body: str = Field(min_length=1, max_length=20_000)


class RecipientOut(BaseModel):
    email: str | None


class SendToRecordOut(BaseModel):
    email_id: uuid.UUID
    to_address: str
    status: EmailStatus
    activity_id: uuid.UUID


class EmailMessageOut(ORMModel):
    id: uuid.UUID
    kind: str
    to_address: str
    subject: str
    status: EmailStatus
    attempts: int
    last_error: str | None
    next_attempt_at: datetime
    sent_at: datetime | None
    created_at: datetime

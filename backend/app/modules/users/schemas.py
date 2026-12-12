import uuid
from datetime import datetime

from pydantic import BaseModel, EmailStr, Field, field_validator

from app.core.permissions import Role
from app.shared.schemas import ORMModel


class UserOut(ORMModel):
    id: uuid.UUID
    organization_id: uuid.UUID
    email: EmailStr
    full_name: str
    role: Role
    team_id: uuid.UUID | None
    is_active: bool
    email_task_reminders: bool
    last_login_at: datetime | None
    created_at: datetime


class UserUpdate(BaseModel):
    """Admins may change any field; other users only their own name and preferences.

    email_task_reminders is personal: only the user themself may change it.
    """

    full_name: str | None = Field(default=None, min_length=1, max_length=200)
    email_task_reminders: bool | None = None
    role: Role | None = None
    team_id: uuid.UUID | None = None
    is_active: bool | None = None


class InvitationCreate(BaseModel):
    email: EmailStr
    role: Role
    team_id: uuid.UUID | None = None

    @field_validator("email")
    @classmethod
    def _lower(cls, v: str) -> str:
        return v.lower()


class InvitationOut(ORMModel):
    id: uuid.UUID
    email: EmailStr
    role: Role
    team_id: uuid.UUID | None
    expires_at: datetime


class InvitationCreated(InvitationOut):
    # Returned once, at creation. The invitee is also emailed the link; the Admin can share
    # it directly if the email doesn't arrive.
    token: str

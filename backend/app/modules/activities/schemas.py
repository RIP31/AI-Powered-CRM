import uuid
from datetime import datetime

from pydantic import BaseModel, Field, model_validator

from app.modules.activities.models import ActivityType
from app.shared.schemas import ORMModel


class ActivityLinks(BaseModel):
    lead_id: uuid.UUID | None = None
    contact_id: uuid.UUID | None = None
    account_id: uuid.UUID | None = None
    deal_id: uuid.UUID | None = None


class ActivityCreate(ActivityLinks):
    type: ActivityType
    subject: str = Field(min_length=1, max_length=200)
    body: str | None = Field(default=None, max_length=20_000)
    occurred_at: datetime | None = Field(default=None, description="Defaults to now")
    duration_minutes: int | None = Field(default=None, ge=0, le=24 * 60)

    @model_validator(mode="after")
    def _has_parent(self) -> "ActivityCreate":
        if not any((self.lead_id, self.contact_id, self.account_id, self.deal_id)):
            raise ValueError("Link the activity to a lead, contact, account or deal")
        return self


class ActivityUpdate(BaseModel):
    subject: str | None = Field(default=None, min_length=1, max_length=200)
    body: str | None = Field(default=None, max_length=20_000)
    occurred_at: datetime | None = None
    duration_minutes: int | None = Field(default=None, ge=0, le=24 * 60)


class ActivityOut(ORMModel):
    id: uuid.UUID
    type: ActivityType
    subject: str
    body: str | None
    occurred_at: datetime
    duration_minutes: int | None
    lead_id: uuid.UUID | None
    contact_id: uuid.UUID | None
    account_id: uuid.UUID | None
    deal_id: uuid.UUID | None
    owner_id: uuid.UUID
    created_at: datetime

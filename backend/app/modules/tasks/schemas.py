import uuid
from datetime import datetime

from pydantic import BaseModel, Field

from app.modules.tasks.models import TaskStatus
from app.shared.enums import Priority
from app.shared.schemas import ORMModel


class TaskCreate(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=10_000)
    assignee_id: uuid.UUID | None = Field(default=None, description="Defaults to yourself")
    due_at: datetime | None = None
    reminder_at: datetime | None = Field(default=None, description="Defaults to due_at")
    priority: Priority = Priority.MEDIUM
    lead_id: uuid.UUID | None = None
    contact_id: uuid.UUID | None = None
    account_id: uuid.UUID | None = None
    deal_id: uuid.UUID | None = None


class TaskUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=10_000)
    assignee_id: uuid.UUID | None = None
    due_at: datetime | None = None
    reminder_at: datetime | None = None
    priority: Priority | None = None
    status: TaskStatus | None = Field(
        default=None, description="open or cancelled; use /complete to complete"
    )


class TaskOut(ORMModel):
    id: uuid.UUID
    title: str
    description: str | None
    assignee_id: uuid.UUID
    created_by_id: uuid.UUID | None
    due_at: datetime | None
    reminder_at: datetime | None
    priority: Priority
    status: TaskStatus
    completed_at: datetime | None
    lead_id: uuid.UUID | None
    contact_id: uuid.UUID | None
    account_id: uuid.UUID | None
    deal_id: uuid.UUID | None
    created_at: datetime
    updated_at: datetime

import uuid
from datetime import datetime

from pydantic import BaseModel, Field

from app.shared.schemas import ORMModel


class TeamCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    manager_id: uuid.UUID | None = None


class TeamUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    manager_id: uuid.UUID | None = None


class TeamOut(ORMModel):
    id: uuid.UUID
    name: str
    manager_id: uuid.UUID | None
    created_at: datetime

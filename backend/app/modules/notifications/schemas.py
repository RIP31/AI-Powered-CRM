import uuid
from datetime import datetime

from app.shared.schemas import ORMModel


class NotificationOut(ORMModel):
    id: uuid.UUID
    kind: str
    title: str
    body: str | None
    task_id: uuid.UUID | None
    read_at: datetime | None
    created_at: datetime

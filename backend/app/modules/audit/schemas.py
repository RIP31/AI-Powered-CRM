import uuid
from datetime import datetime
from typing import Any

from app.shared.schemas import ORMModel


class AuditLogOut(ORMModel):
    id: int
    actor_id: uuid.UUID | None
    action: str
    entity_type: str
    entity_id: str | None
    before: dict[str, Any] | None
    after: dict[str, Any] | None
    ip_address: str | None
    created_at: datetime

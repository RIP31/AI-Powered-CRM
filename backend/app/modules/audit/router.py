import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query

from app.core.deps import SessionDep, require_permission
from app.core.permissions import Permission
from app.modules.audit import service
from app.modules.audit.schemas import AuditLogOut
from app.modules.users.models import User
from app.shared.schemas import Page, PageParams

router = APIRouter(prefix="/audit-logs", tags=["audit"])

CanRead = Annotated[User, Depends(require_permission(Permission.AUDIT_READ))]


@router.get("", response_model=Page[AuditLogOut])
async def list_audit_logs(
    actor: CanRead,
    session: SessionDep,
    page: Annotated[PageParams, Depends()],
    entity_type: Annotated[str | None, Query(max_length=64)] = None,
    actor_id: uuid.UUID | None = None,
) -> Page[AuditLogOut]:
    items, total = await service.list_logs(
        session,
        organization_id=actor.organization_id,
        limit=page.limit,
        offset=page.offset,
        entity_type=entity_type,
        actor_id=actor_id,
    )
    return Page(
        items=[AuditLogOut.model_validate(a) for a in items],
        total=total,
        limit=page.limit,
        offset=page.offset,
    )

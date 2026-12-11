import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, status
from pydantic import BaseModel

from app.core.deps import CurrentUser, SessionDep
from app.modules.notifications import service
from app.modules.notifications.schemas import NotificationOut
from app.shared.schemas import PageParams

router = APIRouter(prefix="/notifications", tags=["notifications"])


class NotificationPage(BaseModel):
    items: list[NotificationOut]
    total: int
    unread: int
    limit: int
    offset: int


@router.get("", response_model=NotificationPage)
async def list_notifications(
    actor: CurrentUser,
    session: SessionDep,
    page: Annotated[PageParams, Depends()],
    unread_only: bool = False,
) -> NotificationPage:
    items, total, unread = await service.list_notifications(
        session, actor, unread_only=unread_only, limit=page.limit, offset=page.offset
    )
    return NotificationPage(
        items=[NotificationOut.model_validate(n) for n in items],
        total=total,
        unread=unread,
        limit=page.limit,
        offset=page.offset,
    )


@router.post("/{notification_id}/read", status_code=status.HTTP_204_NO_CONTENT)
async def mark_read(notification_id: uuid.UUID, actor: CurrentUser, session: SessionDep) -> None:
    await service.mark_read(session, actor, notification_id)


@router.post("/read-all", status_code=status.HTTP_204_NO_CONTENT)
async def mark_all_read(actor: CurrentUser, session: SessionDep) -> None:
    await service.mark_all_read(session, actor)

import uuid
from datetime import UTC, datetime

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import NotFoundError
from app.modules.notifications.models import Notification
from app.modules.users.models import User
from app.shared.crud import paginate


def notify(
    session: AsyncSession,
    *,
    organization_id: uuid.UUID,
    user_id: uuid.UUID,
    kind: str,
    title: str,
    body: str | None = None,
    task_id: uuid.UUID | None = None,
) -> None:
    session.add(
        Notification(
            organization_id=organization_id,
            user_id=user_id,
            kind=kind,
            title=title,
            body=body,
            task_id=task_id,
        )
    )


async def list_notifications(
    session: AsyncSession, actor: User, *, unread_only: bool, limit: int, offset: int
) -> tuple[list[Notification], int, int]:
    query = select(Notification).where(Notification.user_id == actor.id)
    if unread_only:
        query = query.where(Notification.read_at.is_(None))
    rows, total = await paginate(
        session, query.order_by(Notification.created_at.desc()), limit, offset
    )
    unread = await session.scalar(
        select(func.count()).where(Notification.user_id == actor.id, Notification.read_at.is_(None))
    )
    return rows, total, unread or 0


async def mark_read(session: AsyncSession, actor: User, notification_id: uuid.UUID) -> None:
    notification = await session.get(Notification, notification_id)
    if notification is None or notification.user_id != actor.id:
        raise NotFoundError("Notification not found")
    notification.read_at = notification.read_at or datetime.now(UTC)
    await session.commit()


async def mark_all_read(session: AsyncSession, actor: User) -> None:
    await session.execute(
        update(Notification)
        .where(Notification.user_id == actor.id, Notification.read_at.is_(None))
        .values(read_at=datetime.now(UTC))
    )
    await session.commit()

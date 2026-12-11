"""Audit logging helper. Call inside the same transaction as the change being recorded."""

import uuid
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.audit.models import AuditLog

# Never written to the audit log, even if a caller passes them in.
_REDACTED_FIELDS = {"password", "password_hash", "token", "token_hash"}


def _clean(data: dict[str, Any] | None) -> dict[str, Any] | None:
    if data is None:
        return None
    return {k: ("[redacted]" if k in _REDACTED_FIELDS else v) for k, v in data.items()}


def record(
    session: AsyncSession,
    *,
    organization_id: uuid.UUID,
    actor_id: uuid.UUID | None,
    action: str,
    entity_type: str,
    entity_id: uuid.UUID | str | None = None,
    before: dict[str, Any] | None = None,
    after: dict[str, Any] | None = None,
    ip_address: str | None = None,
) -> None:
    session.add(
        AuditLog(
            organization_id=organization_id,
            actor_id=actor_id,
            action=action,
            entity_type=entity_type,
            entity_id=str(entity_id) if entity_id is not None else None,
            before=_clean(before),
            after=_clean(after),
            ip_address=ip_address,
        )
    )


async def list_logs(
    session: AsyncSession,
    *,
    organization_id: uuid.UUID,
    limit: int,
    offset: int,
    entity_type: str | None = None,
    actor_id: uuid.UUID | None = None,
) -> tuple[list[AuditLog], int]:
    query = select(AuditLog).where(AuditLog.organization_id == organization_id)
    if entity_type:
        query = query.where(AuditLog.entity_type == entity_type)
    if actor_id:
        query = query.where(AuditLog.actor_id == actor_id)
    total = await session.scalar(select(func.count()).select_from(query.subquery()))
    rows = await session.scalars(
        query.order_by(AuditLog.created_at.desc(), AuditLog.id.desc()).limit(limit).offset(offset)
    )
    return list(rows), total or 0

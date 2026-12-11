"""Helpers shared by the CRM record modules: scoped lookups, sorting, paging, ownership."""

import uuid
from typing import Any, Protocol, TypeVar

from sqlalchemy import Select, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import AppError, NotFoundError, PermissionDeniedError
from app.core.permissions import Permission, has_permission, owner_scope
from app.modules.users.models import User


class OwnedRecord(Protocol):
    id: Any
    organization_id: Any
    owner_id: Any
    deleted_at: Any


M = TypeVar("M")


def scoped_select(model: Any, actor: User) -> Select[Any]:
    """Live (not soft-deleted) rows of `model` in the actor's organization and owner scope."""
    return select(model).where(
        model.organization_id == actor.organization_id,
        model.deleted_at.is_(None),
        owner_scope(actor, model.owner_id),
    )


async def get_scoped[M](
    session: AsyncSession, model: type[M], actor: User, record_id: uuid.UUID
) -> M:
    record = (
        await session.scalars(scoped_select(model, actor).where(model.id == record_id))  # type: ignore[attr-defined]
    ).first()
    if record is None:
        raise NotFoundError(f"{model.__name__} not found")
    return record  # type: ignore[no-any-return]


async def get_optional_scoped[M](
    session: AsyncSession, model: type[M], actor: User, record_id: uuid.UUID | None
) -> M | None:
    if record_id is None:
        return None
    return await get_scoped(session, model, actor, record_id)


class InvalidSortError(AppError):
    status_code = 422
    title = "Invalid sort"


def apply_sort(
    query: Select[Any], sort: str | None, allowed: dict[str, Any], default: Any
) -> Select[Any]:
    """`sort=-created_at` style ordering, restricted to an allow-list of columns.

    Text columns are listed as func.lower(column) so sorting is case-insensitive whatever
    the database collation is. Empty values always sort last, in either direction, so
    "highest score" or "highest value" never starts with a page of blanks.
    """
    if not sort:
        return query.order_by(default)
    descending = sort.startswith("-")
    key = sort.lstrip("-")
    if key not in allowed:
        raise InvalidSortError(f"Cannot sort by '{key}'. Allowed: {', '.join(sorted(allowed))}")
    column = allowed[key]
    ordered = column.desc() if descending else column.asc()
    return query.order_by(ordered.nulls_last())


async def paginate(
    session: AsyncSession, query: Select[Any], limit: int, offset: int
) -> tuple[list[Any], int]:
    total = await session.scalar(select(func.count()).select_from(query.order_by(None).subquery()))
    rows = await session.scalars(query.limit(limit).offset(offset))
    return list(rows), total or 0


async def resolve_owner(
    session: AsyncSession, actor: User, owner_id: uuid.UUID | None
) -> uuid.UUID:
    """Who will own a new or reassigned record.

    Defaults to the actor. Giving a record to someone else needs the reassign permission,
    and a manager can only hand records to people inside their own scope (their team).
    """
    if owner_id is None or owner_id == actor.id:
        return actor.id
    if not has_permission(actor.role, Permission.RECORDS_REASSIGN):
        raise PermissionDeniedError("You can only own records yourself")
    owner = (
        await session.scalars(
            select(User).where(
                User.id == owner_id,
                User.organization_id == actor.organization_id,
                User.is_active.is_(True),
                owner_scope(actor, User.id),
            )
        )
    ).first()
    if owner is None:
        raise NotFoundError("Owner not found")
    return owner.id


def require(actor: User, permission: Permission) -> None:
    if not has_permission(actor.role, permission):
        raise PermissionDeniedError(f"Missing permission: {permission.value}")


def snapshot(record: Any, fields: tuple[str, ...]) -> dict[str, Any]:
    """JSON-safe dict of selected fields, for audit before/after."""
    out: dict[str, Any] = {}
    for field in fields:
        value = getattr(record, field)
        if isinstance(value, uuid.UUID):
            value = str(value)
        elif hasattr(value, "isoformat"):
            value = value.isoformat()
        elif hasattr(value, "value"):  # enums
            value = value.value
        elif value is not None and not isinstance(value, (str, int, float, bool)):
            value = str(value)  # Decimal
        out[field] = value
    return out

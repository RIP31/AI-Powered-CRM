import uuid
from datetime import UTC, datetime

from sqlalchemy import func
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.permissions import Permission
from app.modules.accounts.models import Account
from app.modules.accounts.schemas import AccountCreate, AccountUpdate
from app.modules.audit import service as audit
from app.modules.users.models import User
from app.shared.crud import (
    apply_sort,
    get_scoped,
    paginate,
    require,
    resolve_owner,
    scoped_select,
    snapshot,
)

AUDIT_FIELDS = (
    "name",
    "industry",
    "website",
    "phone",
    "employee_count",
    "annual_revenue",
    "city",
    "country",
    "owner_id",
)
SORTABLE = {
    "name": func.lower(Account.name),
    "created_at": Account.created_at,
    "updated_at": Account.updated_at,
    "annual_revenue": Account.annual_revenue,
}


async def list_accounts(
    session: AsyncSession,
    actor: User,
    *,
    limit: int,
    offset: int,
    q: str | None = None,
    sort: str | None = None,
    industry: str | None = None,
    owner_id: uuid.UUID | None = None,
) -> tuple[list[Account], int]:
    query = scoped_select(Account, actor)
    if q:
        query = query.where(Account.name.ilike(f"%{q}%"))
    if industry:
        query = query.where(Account.industry == industry)
    if owner_id:
        query = query.where(Account.owner_id == owner_id)
    query = apply_sort(query, sort, SORTABLE, func.lower(Account.name).asc())
    return await paginate(session, query, limit, offset)


async def create_account(session: AsyncSession, actor: User, data: AccountCreate) -> Account:
    owner_id = await resolve_owner(session, actor, data.owner_id)
    account = Account(
        organization_id=actor.organization_id,
        **data.model_dump(exclude={"owner_id"}),
        owner_id=owner_id,
    )
    session.add(account)
    await session.flush()
    audit.record(
        session,
        organization_id=actor.organization_id,
        actor_id=actor.id,
        action="account.created",
        entity_type="account",
        entity_id=account.id,
        after=snapshot(account, AUDIT_FIELDS),
    )
    await session.commit()
    await session.refresh(account)
    return account


async def update_account(
    session: AsyncSession, actor: User, account_id: uuid.UUID, data: AccountUpdate
) -> Account:
    account = await get_scoped(session, Account, actor, account_id)
    changes = data.model_dump(exclude_unset=True)
    if "owner_id" in changes:
        changes["owner_id"] = await resolve_owner(session, actor, changes["owner_id"])
    before = snapshot(account, AUDIT_FIELDS)
    for field, value in changes.items():
        setattr(account, field, value)
    audit.record(
        session,
        organization_id=actor.organization_id,
        actor_id=actor.id,
        action="account.updated",
        entity_type="account",
        entity_id=account.id,
        before=before,
        after=snapshot(account, AUDIT_FIELDS),
    )
    await session.commit()
    await session.refresh(account)
    return account


async def delete_account(session: AsyncSession, actor: User, account_id: uuid.UUID) -> None:
    require(actor, Permission.RECORDS_DELETE)
    account = await get_scoped(session, Account, actor, account_id)
    account.deleted_at = datetime.now(UTC)
    audit.record(
        session,
        organization_id=actor.organization_id,
        actor_id=actor.id,
        action="account.deleted",
        entity_type="account",
        entity_id=account.id,
        before=snapshot(account, AUDIT_FIELDS),
    )
    await session.commit()

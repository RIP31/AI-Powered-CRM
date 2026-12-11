import uuid
from datetime import UTC, datetime

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import ConflictError
from app.core.permissions import Permission
from app.modules.accounts.models import Account
from app.modules.audit import service as audit
from app.modules.contacts.models import Contact
from app.modules.contacts.schemas import ContactCreate, ContactUpdate
from app.modules.users.models import User
from app.shared.crud import (
    apply_sort,
    get_optional_scoped,
    get_scoped,
    paginate,
    require,
    resolve_owner,
    scoped_select,
    snapshot,
)

AUDIT_FIELDS = ("first_name", "last_name", "email", "phone", "job_title", "account_id", "owner_id")
SORTABLE = {
    "last_name": func.lower(Contact.last_name),
    "first_name": func.lower(Contact.first_name),
    "created_at": Contact.created_at,
    "updated_at": Contact.updated_at,
}


async def _ensure_email_free(
    session: AsyncSession,
    organization_id: uuid.UUID,
    email: str | None,
    exclude_id: uuid.UUID | None = None,
) -> None:
    """Checked across the whole organization, not the actor's scope: duplicates are org-wide."""
    if not email:
        return
    query = select(Contact.id).where(
        Contact.organization_id == organization_id,
        Contact.deleted_at.is_(None),
        func.lower(Contact.email) == email.lower(),
    )
    if exclude_id:
        query = query.where(Contact.id != exclude_id)
    if await session.scalar(query):
        raise ConflictError("A contact with this email already exists")


async def list_contacts(
    session: AsyncSession,
    actor: User,
    *,
    limit: int,
    offset: int,
    q: str | None = None,
    sort: str | None = None,
    account_id: uuid.UUID | None = None,
    owner_id: uuid.UUID | None = None,
) -> tuple[list[Contact], int]:
    query = scoped_select(Contact, actor)
    if q:
        pattern = f"%{q}%"
        query = query.where(
            (Contact.first_name + " " + Contact.last_name).ilike(pattern)
            | Contact.email.ilike(pattern)
        )
    if account_id:
        query = query.where(Contact.account_id == account_id)
    if owner_id:
        query = query.where(Contact.owner_id == owner_id)
    query = apply_sort(query, sort, SORTABLE, func.lower(Contact.last_name).asc())
    return await paginate(session, query, limit, offset)


async def build_contact(session: AsyncSession, actor: User, data: ContactCreate) -> Contact:
    """Validate and add a contact without committing (used by lead conversion too)."""
    await get_optional_scoped(session, Account, actor, data.account_id)
    await _ensure_email_free(session, actor.organization_id, data.email)
    owner_id = await resolve_owner(session, actor, data.owner_id)
    contact = Contact(
        organization_id=actor.organization_id,
        **data.model_dump(exclude={"owner_id"}),
        owner_id=owner_id,
    )
    session.add(contact)
    await session.flush()
    audit.record(
        session,
        organization_id=actor.organization_id,
        actor_id=actor.id,
        action="contact.created",
        entity_type="contact",
        entity_id=contact.id,
        after=snapshot(contact, AUDIT_FIELDS),
    )
    return contact


async def create_contact(session: AsyncSession, actor: User, data: ContactCreate) -> Contact:
    contact = await build_contact(session, actor, data)
    await session.commit()
    await session.refresh(contact)
    return contact


async def update_contact(
    session: AsyncSession, actor: User, contact_id: uuid.UUID, data: ContactUpdate
) -> Contact:
    contact = await get_scoped(session, Contact, actor, contact_id)
    changes = data.model_dump(exclude_unset=True)
    if changes.get("account_id"):
        await get_scoped(session, Account, actor, changes["account_id"])
    if "email" in changes:
        await _ensure_email_free(session, actor.organization_id, changes["email"], contact.id)
    if "owner_id" in changes:
        changes["owner_id"] = await resolve_owner(session, actor, changes["owner_id"])
    before = snapshot(contact, AUDIT_FIELDS)
    for field, value in changes.items():
        setattr(contact, field, value)
    audit.record(
        session,
        organization_id=actor.organization_id,
        actor_id=actor.id,
        action="contact.updated",
        entity_type="contact",
        entity_id=contact.id,
        before=before,
        after=snapshot(contact, AUDIT_FIELDS),
    )
    await session.commit()
    await session.refresh(contact)
    return contact


async def delete_contact(session: AsyncSession, actor: User, contact_id: uuid.UUID) -> None:
    require(actor, Permission.RECORDS_DELETE)
    contact = await get_scoped(session, Contact, actor, contact_id)
    contact.deleted_at = datetime.now(UTC)
    audit.record(
        session,
        organization_id=actor.organization_id,
        actor_id=actor.id,
        action="contact.deleted",
        entity_type="contact",
        entity_id=contact.id,
        before=snapshot(contact, AUDIT_FIELDS),
    )
    await session.commit()

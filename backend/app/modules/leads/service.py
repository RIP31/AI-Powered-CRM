"""Leads: CRUD, assignment, and conversion into contact + account + deal."""

import uuid
from datetime import UTC, datetime

from sqlalchemy import func, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import ConflictError
from app.core.permissions import Permission
from app.modules.accounts.models import Account
from app.modules.activities.models import Activity
from app.modules.audit import service as audit
from app.modules.contacts.schemas import ContactCreate
from app.modules.contacts.service import build_contact
from app.modules.deals.schemas import DealCreate
from app.modules.deals.service import build_deal
from app.modules.leads.models import Lead, LeadSource, LeadStatus
from app.modules.leads.schemas import LeadConvert, LeadCreate, LeadUpdate
from app.modules.scoring.service import score_leads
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
from app.shared.enums import Priority

AUDIT_FIELDS = (
    "first_name",
    "last_name",
    "email",
    "company_name",
    "source",
    "status",
    "priority",
    "estimated_value",
    "owner_id",
)
SORTABLE = {
    "created_at": Lead.created_at,
    "updated_at": Lead.updated_at,
    "last_name": func.lower(Lead.last_name),
    "company_name": func.lower(Lead.company_name),
    "estimated_value": Lead.estimated_value,
    "score": Lead.score,
}


async def list_leads(
    session: AsyncSession,
    actor: User,
    *,
    limit: int,
    offset: int,
    q: str | None = None,
    sort: str | None = None,
    status: LeadStatus | None = None,
    source: LeadSource | None = None,
    priority: Priority | None = None,
    owner_id: uuid.UUID | None = None,
) -> tuple[list[Lead], int]:
    query = scoped_select(Lead, actor)
    if q:
        pattern = f"%{q}%"
        query = query.where(
            (Lead.first_name + " " + Lead.last_name).ilike(pattern)
            | Lead.email.ilike(pattern)
            | Lead.company_name.ilike(pattern)
        )
    for column, value in (
        (Lead.status, status),
        (Lead.source, source),
        (Lead.priority, priority),
        (Lead.owner_id, owner_id),
    ):
        if value is not None:
            query = query.where(column == value)
    query = apply_sort(query, sort, SORTABLE, Lead.created_at.desc())
    return await paginate(session, query, limit, offset)


async def create_lead(session: AsyncSession, actor: User, data: LeadCreate) -> Lead:
    owner_id = await resolve_owner(session, actor, data.owner_id)
    lead = Lead(
        organization_id=actor.organization_id,
        owner_id=owner_id,
        **data.model_dump(exclude={"owner_id"}),
    )
    session.add(lead)
    await session.flush()
    await score_leads(session, [lead])
    audit.record(
        session,
        organization_id=actor.organization_id,
        actor_id=actor.id,
        action="lead.created",
        entity_type="lead",
        entity_id=lead.id,
        after=snapshot(lead, AUDIT_FIELDS),
    )
    await session.commit()
    await session.refresh(lead)
    return lead


def _ensure_open(lead: Lead) -> None:
    if lead.status is LeadStatus.CONVERTED:
        raise ConflictError("This lead has already been converted")


async def update_lead(
    session: AsyncSession, actor: User, lead_id: uuid.UUID, data: LeadUpdate
) -> Lead:
    lead = await get_scoped(session, Lead, actor, lead_id)
    _ensure_open(lead)
    changes = data.model_dump(exclude_unset=True)
    for required in ("first_name", "last_name", "source", "status", "priority"):
        if required in changes and changes[required] is None:
            changes.pop(required)
    before = snapshot(lead, AUDIT_FIELDS)
    for field, value in changes.items():
        setattr(lead, field, value)
    await score_leads(session, [lead])
    audit.record(
        session,
        organization_id=actor.organization_id,
        actor_id=actor.id,
        action="lead.updated",
        entity_type="lead",
        entity_id=lead.id,
        before=before,
        after=snapshot(lead, AUDIT_FIELDS),
    )
    await session.commit()
    await session.refresh(lead)
    return lead


async def assign_lead(
    session: AsyncSession, actor: User, lead_id: uuid.UUID, owner_id: uuid.UUID
) -> Lead:
    require(actor, Permission.RECORDS_REASSIGN)
    lead = await get_scoped(session, Lead, actor, lead_id)
    _ensure_open(lead)
    new_owner = await resolve_owner(session, actor, owner_id)
    before = snapshot(lead, AUDIT_FIELDS)
    lead.owner_id = new_owner
    audit.record(
        session,
        organization_id=actor.organization_id,
        actor_id=actor.id,
        action="lead.assigned",
        entity_type="lead",
        entity_id=lead.id,
        before=before,
        after=snapshot(lead, AUDIT_FIELDS),
    )
    await session.commit()
    await session.refresh(lead)
    return lead


async def delete_lead(session: AsyncSession, actor: User, lead_id: uuid.UUID) -> None:
    require(actor, Permission.RECORDS_DELETE)
    lead = await get_scoped(session, Lead, actor, lead_id)
    lead.deleted_at = datetime.now(UTC)
    audit.record(
        session,
        organization_id=actor.organization_id,
        actor_id=actor.id,
        action="lead.deleted",
        entity_type="lead",
        entity_id=lead.id,
        before=snapshot(lead, AUDIT_FIELDS),
    )
    await session.commit()


async def convert_lead(
    session: AsyncSession, actor: User, lead_id: uuid.UUID, options: LeadConvert
) -> tuple[Lead, uuid.UUID, uuid.UUID | None, uuid.UUID | None]:
    """Create the contact (+ account, + deal) and close the lead, all or nothing.

    Nothing is committed until every step succeeds; any error rolls the whole conversion back.
    The new records keep the lead's owner. The lead's activities move to the new contact.
    """
    lead = await get_scoped(session, Lead, actor, lead_id)
    _ensure_open(lead)
    if lead.status is LeadStatus.UNQUALIFIED:
        raise ConflictError("Unqualified leads cannot be converted; change the status first")
    try:
        account_id: uuid.UUID | None = None
        if options.account_id is not None:
            account_id = (await get_scoped(session, Account, actor, options.account_id)).id
        elif options.create_account and lead.company_name:
            account = Account(
                organization_id=actor.organization_id,
                owner_id=lead.owner_id,
                name=lead.company_name,
            )
            session.add(account)
            await session.flush()
            account_id = account.id
            audit.record(
                session,
                organization_id=actor.organization_id,
                actor_id=actor.id,
                action="account.created",
                entity_type="account",
                entity_id=account.id,
                after={"name": account.name, "from_lead": str(lead.id)},
            )

        contact = await build_contact(
            session,
            actor,
            ContactCreate(
                first_name=lead.first_name,
                last_name=lead.last_name,
                email=lead.email,
                phone=lead.phone,
                job_title=lead.job_title,
                account_id=account_id,
                owner_id=lead.owner_id,
            ),
        )

        deal_id: uuid.UUID | None = None
        if options.create_deal:
            default_name = f"{lead.company_name or f'{lead.first_name} {lead.last_name}'} deal"
            deal = await build_deal(
                session,
                actor,
                DealCreate(
                    name=options.deal_name or default_name,
                    amount=options.deal_amount
                    if options.deal_amount is not None
                    else lead.estimated_value,
                    pipeline_id=options.pipeline_id,
                    account_id=account_id,
                    contact_id=contact.id,
                    expected_close_date=options.expected_close_date.date()
                    if options.expected_close_date
                    else None,
                    owner_id=lead.owner_id,
                ),
            )
            deal_id = deal.id

        await session.execute(
            update(Activity)
            .where(Activity.lead_id == lead.id, Activity.contact_id.is_(None))
            .values(contact_id=contact.id, account_id=account_id, deal_id=deal_id)
        )
        before = snapshot(lead, AUDIT_FIELDS)
        lead.status = LeadStatus.CONVERTED
        lead.converted_at = datetime.now(UTC)
        lead.converted_contact_id = contact.id
        lead.converted_account_id = account_id
        lead.converted_deal_id = deal_id
        audit.record(
            session,
            organization_id=actor.organization_id,
            actor_id=actor.id,
            action="lead.converted",
            entity_type="lead",
            entity_id=lead.id,
            before=before,
            after={
                **snapshot(lead, AUDIT_FIELDS),
                "contact_id": str(contact.id),
                "account_id": str(account_id) if account_id else None,
                "deal_id": str(deal_id) if deal_id else None,
            },
        )
        await session.commit()
    except Exception:
        await session.rollback()
        raise
    await session.refresh(lead)
    return lead, contact.id, account_id, deal_id

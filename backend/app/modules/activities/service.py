import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import PermissionDeniedError
from app.core.permissions import Permission, Role, has_permission
from app.modules.accounts.models import Account
from app.modules.activities.models import Activity, ActivityType
from app.modules.activities.schemas import ActivityCreate, ActivityUpdate
from app.modules.audit import service as audit
from app.modules.contacts.models import Contact
from app.modules.deals.models import Deal
from app.modules.leads.models import Lead
from app.modules.scoring.service import rescore_lead
from app.modules.users.models import User
from app.shared.crud import apply_sort, get_scoped, paginate, scoped_select, snapshot
from app.shared.links import Links, validate_links

AUDIT_FIELDS = ("type", "subject", "occurred_at", "lead_id", "contact_id", "account_id", "deal_id")
SORTABLE = {"occurred_at": Activity.occurred_at, "created_at": Activity.created_at}

# Which parent column a timeline reads, per parent model.
PARENT_COLUMNS: dict[type[Any], Any] = {
    Lead: Activity.lead_id,
    Contact: Activity.contact_id,
    Account: Activity.account_id,
    Deal: Activity.deal_id,
}


async def list_activities(
    session: AsyncSession,
    actor: User,
    *,
    limit: int,
    offset: int,
    sort: str | None = None,
    type: ActivityType | None = None,
    owner_id: uuid.UUID | None = None,
) -> tuple[list[Activity], int]:
    """Activities logged by people in the actor's scope."""
    query = scoped_select(Activity, actor)
    if type:
        query = query.where(Activity.type == type)
    if owner_id:
        query = query.where(Activity.owner_id == owner_id)
    query = apply_sort(query, sort, SORTABLE, Activity.occurred_at.desc())
    return await paginate(session, query, limit, offset)


async def timeline(
    session: AsyncSession,
    actor: User,
    parent_model: type[Any],
    parent_id: uuid.UUID,
    *,
    limit: int,
    offset: int,
) -> tuple[list[Activity], int]:
    """Every activity on a record the actor can see, whoever logged it.

    A rep sees the call their manager logged on the rep's contact: visibility follows the
    record, not the person who logged the activity.
    """
    parent = await get_scoped(session, parent_model, actor, parent_id)
    query = (
        select(Activity)
        .where(
            Activity.organization_id == actor.organization_id,
            Activity.deleted_at.is_(None),
            PARENT_COLUMNS[parent_model] == parent.id,
        )
        .order_by(Activity.occurred_at.desc(), Activity.id)
    )
    return await paginate(session, query, limit, offset)


async def create_activity(session: AsyncSession, actor: User, data: ActivityCreate) -> Activity:
    links = Links(data.lead_id, data.contact_id, data.account_id, data.deal_id)
    await validate_links(session, actor, links)
    activity = Activity(
        organization_id=actor.organization_id,
        owner_id=actor.id,
        **data.model_dump(exclude={"occurred_at"}),
        occurred_at=data.occurred_at or datetime.now(UTC),
    )
    session.add(activity)
    await session.flush()
    audit.record(
        session,
        organization_id=actor.organization_id,
        actor_id=actor.id,
        action="activity.created",
        entity_type="activity",
        entity_id=activity.id,
        after=snapshot(activity, AUDIT_FIELDS),
    )
    await rescore_lead(session, activity.lead_id)  # activity count is a scoring feature
    await session.commit()
    await session.refresh(activity)
    return activity


async def _own_or_privileged(
    session: AsyncSession, actor: User, activity_id: uuid.UUID
) -> Activity:
    activity = await get_scoped(session, Activity, actor, activity_id)
    # Reps may edit only what they logged; scope already guarantees managers stay in team.
    if activity.owner_id != actor.id and actor.role is Role.SALES_REP:
        raise PermissionDeniedError("You can only change activities you logged")
    return activity


async def update_activity(
    session: AsyncSession, actor: User, activity_id: uuid.UUID, data: ActivityUpdate
) -> Activity:
    activity = await _own_or_privileged(session, actor, activity_id)
    changes = {
        k: v
        for k, v in data.model_dump(exclude_unset=True).items()
        if not (k in ("subject", "occurred_at") and v is None)
    }
    before = snapshot(activity, AUDIT_FIELDS)
    for field, value in changes.items():
        setattr(activity, field, value)
    audit.record(
        session,
        organization_id=actor.organization_id,
        actor_id=actor.id,
        action="activity.updated",
        entity_type="activity",
        entity_id=activity.id,
        before=before,
        after=snapshot(activity, AUDIT_FIELDS),
    )
    await session.commit()
    await session.refresh(activity)
    return activity


async def delete_activity(session: AsyncSession, actor: User, activity_id: uuid.UUID) -> None:
    activity = await _own_or_privileged(session, actor, activity_id)
    if activity.owner_id != actor.id and not has_permission(actor.role, Permission.RECORDS_DELETE):
        raise PermissionDeniedError("Missing permission: records:delete")
    activity.deleted_at = datetime.now(UTC)
    audit.record(
        session,
        organization_id=actor.organization_id,
        actor_id=actor.id,
        action="activity.deleted",
        entity_type="activity",
        entity_id=activity.id,
        before=snapshot(activity, AUDIT_FIELDS),
    )
    await session.flush()
    await rescore_lead(session, activity.lead_id)
    await session.commit()

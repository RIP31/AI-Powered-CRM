import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, status

from app.core.deps import CurrentUser, SessionDep
from app.modules.activities import service as activities
from app.modules.activities.schemas import ActivityOut
from app.modules.leads import service
from app.modules.leads.models import Lead, LeadSource, LeadStatus
from app.modules.leads.schemas import (
    LeadAssign,
    LeadConversionOut,
    LeadConvert,
    LeadCreate,
    LeadOut,
    LeadUpdate,
)
from app.shared.crud import get_scoped
from app.shared.enums import Priority
from app.shared.schemas import ListParams, Page, PageParams

router = APIRouter(prefix="/leads", tags=["leads"])


@router.get("", response_model=Page[LeadOut])
async def list_leads(
    actor: CurrentUser,
    session: SessionDep,
    params: Annotated[ListParams, Depends()],
    status: LeadStatus | None = None,
    source: LeadSource | None = None,
    priority: Priority | None = None,
    owner_id: uuid.UUID | None = None,
) -> Page[LeadOut]:
    items, total = await service.list_leads(
        session,
        actor,
        limit=params.limit,
        offset=params.offset,
        q=params.q,
        sort=params.sort,
        status=status,
        source=source,
        priority=priority,
        owner_id=owner_id,
    )
    return Page(
        items=[LeadOut.model_validate(x) for x in items],
        total=total,
        limit=params.limit,
        offset=params.offset,
    )


@router.post("", response_model=LeadOut, status_code=status.HTTP_201_CREATED)
async def create_lead(data: LeadCreate, actor: CurrentUser, session: SessionDep) -> LeadOut:
    return LeadOut.model_validate(await service.create_lead(session, actor, data))


@router.get("/{lead_id}", response_model=LeadOut)
async def get_lead(lead_id: uuid.UUID, actor: CurrentUser, session: SessionDep) -> LeadOut:
    return LeadOut.model_validate(await get_scoped(session, Lead, actor, lead_id))


@router.patch("/{lead_id}", response_model=LeadOut)
async def update_lead(
    lead_id: uuid.UUID, data: LeadUpdate, actor: CurrentUser, session: SessionDep
) -> LeadOut:
    return LeadOut.model_validate(await service.update_lead(session, actor, lead_id, data))


@router.delete("/{lead_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_lead(lead_id: uuid.UUID, actor: CurrentUser, session: SessionDep) -> None:
    await service.delete_lead(session, actor, lead_id)


@router.post("/{lead_id}/assign", response_model=LeadOut)
async def assign_lead(
    lead_id: uuid.UUID, data: LeadAssign, actor: CurrentUser, session: SessionDep
) -> LeadOut:
    """Admins and managers hand a lead to another rep (managers: within their team)."""
    return LeadOut.model_validate(await service.assign_lead(session, actor, lead_id, data.owner_id))


@router.post("/{lead_id}/convert", response_model=LeadConversionOut)
async def convert_lead(
    lead_id: uuid.UUID, data: LeadConvert, actor: CurrentUser, session: SessionDep
) -> LeadConversionOut:
    """Create a contact, optionally an account and a deal, and close the lead. All or nothing."""
    lead, contact_id, account_id, deal_id = await service.convert_lead(
        session, actor, lead_id, data
    )
    return LeadConversionOut(
        lead=LeadOut.model_validate(lead),
        contact_id=contact_id,
        account_id=account_id,
        deal_id=deal_id,
    )


@router.get("/{lead_id}/timeline", response_model=Page[ActivityOut])
async def lead_timeline(
    lead_id: uuid.UUID,
    actor: CurrentUser,
    session: SessionDep,
    page: Annotated[PageParams, Depends()],
) -> Page[ActivityOut]:
    items, total = await activities.timeline(
        session, actor, Lead, lead_id, limit=page.limit, offset=page.offset
    )
    return Page(
        items=[ActivityOut.model_validate(a) for a in items],
        total=total,
        limit=page.limit,
        offset=page.offset,
    )

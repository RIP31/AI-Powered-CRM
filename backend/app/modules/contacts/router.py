import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, status

from app.core.deps import CurrentUser, SessionDep
from app.modules.activities import service as activities
from app.modules.activities.schemas import ActivityOut
from app.modules.contacts import service
from app.modules.contacts.models import Contact
from app.modules.contacts.schemas import ContactCreate, ContactOut, ContactUpdate
from app.shared.crud import get_scoped
from app.shared.schemas import ListParams, Page, PageParams

router = APIRouter(prefix="/contacts", tags=["contacts"])


@router.get("", response_model=Page[ContactOut])
async def list_contacts(
    actor: CurrentUser,
    session: SessionDep,
    params: Annotated[ListParams, Depends()],
    account_id: uuid.UUID | None = None,
    owner_id: uuid.UUID | None = None,
) -> Page[ContactOut]:
    items, total = await service.list_contacts(
        session,
        actor,
        limit=params.limit,
        offset=params.offset,
        q=params.q,
        sort=params.sort,
        account_id=account_id,
        owner_id=owner_id,
    )
    return Page(
        items=[ContactOut.model_validate(c) for c in items],
        total=total,
        limit=params.limit,
        offset=params.offset,
    )


@router.post("", response_model=ContactOut, status_code=status.HTTP_201_CREATED)
async def create_contact(
    data: ContactCreate, actor: CurrentUser, session: SessionDep
) -> ContactOut:
    return ContactOut.model_validate(await service.create_contact(session, actor, data))


@router.get("/{contact_id}", response_model=ContactOut)
async def get_contact(contact_id: uuid.UUID, actor: CurrentUser, session: SessionDep) -> ContactOut:
    return ContactOut.model_validate(await get_scoped(session, Contact, actor, contact_id))


@router.patch("/{contact_id}", response_model=ContactOut)
async def update_contact(
    contact_id: uuid.UUID, data: ContactUpdate, actor: CurrentUser, session: SessionDep
) -> ContactOut:
    return ContactOut.model_validate(await service.update_contact(session, actor, contact_id, data))


@router.delete("/{contact_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_contact(contact_id: uuid.UUID, actor: CurrentUser, session: SessionDep) -> None:
    await service.delete_contact(session, actor, contact_id)


@router.get("/{contact_id}/timeline", response_model=Page[ActivityOut])
async def contact_timeline(
    contact_id: uuid.UUID,
    actor: CurrentUser,
    session: SessionDep,
    page: Annotated[PageParams, Depends()],
) -> Page[ActivityOut]:
    items, total = await activities.timeline(
        session, actor, Contact, contact_id, limit=page.limit, offset=page.offset
    )
    return Page(
        items=[ActivityOut.model_validate(a) for a in items],
        total=total,
        limit=page.limit,
        offset=page.offset,
    )

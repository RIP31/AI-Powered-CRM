import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query, status

from app.core.deps import CurrentUser, SessionDep
from app.modules.accounts import service
from app.modules.accounts.models import Account
from app.modules.accounts.schemas import AccountCreate, AccountOut, AccountUpdate
from app.modules.activities import service as activities
from app.modules.activities.schemas import ActivityOut
from app.shared.crud import get_scoped
from app.shared.schemas import ListParams, Page, PageParams

router = APIRouter(prefix="/accounts", tags=["accounts"])


@router.get("", response_model=Page[AccountOut])
async def list_accounts(
    actor: CurrentUser,
    session: SessionDep,
    params: Annotated[ListParams, Depends()],
    industry: Annotated[str | None, Query(max_length=100)] = None,
    owner_id: uuid.UUID | None = None,
) -> Page[AccountOut]:
    items, total = await service.list_accounts(
        session,
        actor,
        limit=params.limit,
        offset=params.offset,
        q=params.q,
        sort=params.sort,
        industry=industry,
        owner_id=owner_id,
    )
    return Page(
        items=[AccountOut.model_validate(a) for a in items],
        total=total,
        limit=params.limit,
        offset=params.offset,
    )


@router.post("", response_model=AccountOut, status_code=status.HTTP_201_CREATED)
async def create_account(
    data: AccountCreate, actor: CurrentUser, session: SessionDep
) -> AccountOut:
    return AccountOut.model_validate(await service.create_account(session, actor, data))


@router.get("/{account_id}", response_model=AccountOut)
async def get_account(account_id: uuid.UUID, actor: CurrentUser, session: SessionDep) -> AccountOut:
    return AccountOut.model_validate(await get_scoped(session, Account, actor, account_id))


@router.patch("/{account_id}", response_model=AccountOut)
async def update_account(
    account_id: uuid.UUID, data: AccountUpdate, actor: CurrentUser, session: SessionDep
) -> AccountOut:
    return AccountOut.model_validate(await service.update_account(session, actor, account_id, data))


@router.delete("/{account_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_account(account_id: uuid.UUID, actor: CurrentUser, session: SessionDep) -> None:
    await service.delete_account(session, actor, account_id)


@router.get("/{account_id}/timeline", response_model=Page[ActivityOut])
async def account_timeline(
    account_id: uuid.UUID,
    actor: CurrentUser,
    session: SessionDep,
    page: Annotated[PageParams, Depends()],
) -> Page[ActivityOut]:
    items, total = await activities.timeline(
        session, actor, Account, account_id, limit=page.limit, offset=page.offset
    )
    return Page(
        items=[ActivityOut.model_validate(a) for a in items],
        total=total,
        limit=page.limit,
        offset=page.offset,
    )

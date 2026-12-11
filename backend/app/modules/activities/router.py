import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, status

from app.core.deps import CurrentUser, SessionDep
from app.modules.activities import service
from app.modules.activities.models import Activity, ActivityType
from app.modules.activities.schemas import ActivityCreate, ActivityOut, ActivityUpdate
from app.shared.crud import get_scoped
from app.shared.schemas import ListParams, Page

router = APIRouter(prefix="/activities", tags=["activities"])


@router.get("", response_model=Page[ActivityOut])
async def list_activities(
    actor: CurrentUser,
    session: SessionDep,
    params: Annotated[ListParams, Depends()],
    type: ActivityType | None = None,
    owner_id: uuid.UUID | None = None,
) -> Page[ActivityOut]:
    items, total = await service.list_activities(
        session,
        actor,
        limit=params.limit,
        offset=params.offset,
        sort=params.sort,
        type=type,
        owner_id=owner_id,
    )
    return Page(
        items=[ActivityOut.model_validate(a) for a in items],
        total=total,
        limit=params.limit,
        offset=params.offset,
    )


@router.post("", response_model=ActivityOut, status_code=status.HTTP_201_CREATED)
async def create_activity(
    data: ActivityCreate, actor: CurrentUser, session: SessionDep
) -> ActivityOut:
    return ActivityOut.model_validate(await service.create_activity(session, actor, data))


@router.get("/{activity_id}", response_model=ActivityOut)
async def get_activity(
    activity_id: uuid.UUID, actor: CurrentUser, session: SessionDep
) -> ActivityOut:
    return ActivityOut.model_validate(await get_scoped(session, Activity, actor, activity_id))


@router.patch("/{activity_id}", response_model=ActivityOut)
async def update_activity(
    activity_id: uuid.UUID, data: ActivityUpdate, actor: CurrentUser, session: SessionDep
) -> ActivityOut:
    return ActivityOut.model_validate(
        await service.update_activity(session, actor, activity_id, data)
    )


@router.delete("/{activity_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_activity(activity_id: uuid.UUID, actor: CurrentUser, session: SessionDep) -> None:
    await service.delete_activity(session, actor, activity_id)

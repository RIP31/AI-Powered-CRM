import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, status

from app.core.deps import CurrentUser, SessionDep
from app.modules.activities import service as activities
from app.modules.activities.schemas import ActivityOut
from app.modules.deals import service
from app.modules.deals.models import Deal, DealStatus
from app.modules.deals.schemas import (
    DealCreate,
    DealOut,
    DealUpdate,
    MoveStage,
    PipelineBoard,
    PipelineCreate,
    PipelineOut,
    StageHistoryOut,
)
from app.shared.crud import get_scoped
from app.shared.schemas import ListParams, Page, PageParams

pipelines_router = APIRouter(prefix="/pipelines", tags=["pipelines"])
router = APIRouter(prefix="/deals", tags=["deals"])


@pipelines_router.get("", response_model=list[PipelineOut])
async def list_pipelines(actor: CurrentUser, session: SessionDep) -> list[PipelineOut]:
    return await service.list_pipelines(session, actor)


@pipelines_router.post("", response_model=PipelineOut, status_code=status.HTTP_201_CREATED)
async def create_pipeline(
    data: PipelineCreate, actor: CurrentUser, session: SessionDep
) -> PipelineOut:
    return await service.create_pipeline(session, actor, data)


@pipelines_router.get("/{pipeline_id}/board", response_model=PipelineBoard)
async def pipeline_board(
    pipeline_id: uuid.UUID,
    actor: CurrentUser,
    session: SessionDep,
    owner_id: uuid.UUID | None = None,
) -> PipelineBoard:
    """The visual pipeline: each stage with its deals, deal count, total and weighted value."""
    return await service.board(session, actor, pipeline_id, owner_id)


@router.get("", response_model=Page[DealOut])
async def list_deals(
    actor: CurrentUser,
    session: SessionDep,
    params: Annotated[ListParams, Depends()],
    status: DealStatus | None = None,
    pipeline_id: uuid.UUID | None = None,
    stage_id: uuid.UUID | None = None,
    account_id: uuid.UUID | None = None,
    owner_id: uuid.UUID | None = None,
) -> Page[DealOut]:
    items, total = await service.list_deals(
        session,
        actor,
        limit=params.limit,
        offset=params.offset,
        q=params.q,
        sort=params.sort,
        status=status,
        pipeline_id=pipeline_id,
        stage_id=stage_id,
        account_id=account_id,
        owner_id=owner_id,
    )
    return Page(
        items=[DealOut.model_validate(d) for d in items],
        total=total,
        limit=params.limit,
        offset=params.offset,
    )


@router.post("", response_model=DealOut, status_code=status.HTTP_201_CREATED)
async def create_deal(data: DealCreate, actor: CurrentUser, session: SessionDep) -> DealOut:
    return DealOut.model_validate(await service.create_deal(session, actor, data))


@router.get("/{deal_id}", response_model=DealOut)
async def get_deal(deal_id: uuid.UUID, actor: CurrentUser, session: SessionDep) -> DealOut:
    return DealOut.model_validate(await get_scoped(session, Deal, actor, deal_id))


@router.patch("/{deal_id}", response_model=DealOut)
async def update_deal(
    deal_id: uuid.UUID, data: DealUpdate, actor: CurrentUser, session: SessionDep
) -> DealOut:
    return DealOut.model_validate(await service.update_deal(session, actor, deal_id, data))


@router.delete("/{deal_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_deal(deal_id: uuid.UUID, actor: CurrentUser, session: SessionDep) -> None:
    await service.delete_deal(session, actor, deal_id)


@router.post("/{deal_id}/move-stage", response_model=DealOut)
async def move_stage(
    deal_id: uuid.UUID, data: MoveStage, actor: CurrentUser, session: SessionDep
) -> DealOut:
    """Move a deal to another stage of its pipeline. Won/lost stages close it."""
    return DealOut.model_validate(await service.move_stage(session, actor, deal_id, data))


@router.get("/{deal_id}/stage-history", response_model=list[StageHistoryOut])
async def stage_history(
    deal_id: uuid.UUID, actor: CurrentUser, session: SessionDep
) -> list[StageHistoryOut]:
    rows = await service.stage_history(session, actor, deal_id)
    return [StageHistoryOut.model_validate(r) for r in rows]


@router.get("/{deal_id}/timeline", response_model=Page[ActivityOut])
async def deal_timeline(
    deal_id: uuid.UUID,
    actor: CurrentUser,
    session: SessionDep,
    page: Annotated[PageParams, Depends()],
) -> Page[ActivityOut]:
    items, total = await activities.timeline(
        session, actor, Deal, deal_id, limit=page.limit, offset=page.offset
    )
    return Page(
        items=[ActivityOut.model_validate(a) for a in items],
        total=total,
        limit=page.limit,
        offset=page.offset,
    )

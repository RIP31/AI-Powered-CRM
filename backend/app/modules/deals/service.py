"""Pipelines, deals, stage moves with history, and the pipeline board."""

import uuid
from datetime import UTC, datetime
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import ConflictError, NotFoundError
from app.core.permissions import Permission
from app.modules.accounts.models import Account
from app.modules.audit import service as audit
from app.modules.contacts.models import Contact
from app.modules.deals.models import Deal, DealStageHistory, DealStatus, Pipeline, Stage
from app.modules.deals.schemas import (
    BoardColumn,
    DealCreate,
    DealOut,
    DealUpdate,
    MoveStage,
    PipelineBoard,
    PipelineCreate,
    PipelineOut,
    StageOut,
)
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

AUDIT_FIELDS = (
    "name",
    "account_id",
    "contact_id",
    "stage_id",
    "amount",
    "currency",
    "expected_close_date",
    "status",
    "owner_id",
)
SORTABLE = {
    "name": func.lower(Deal.name),
    "amount": Deal.amount,
    "expected_close_date": Deal.expected_close_date,
    "created_at": Deal.created_at,
    "updated_at": Deal.updated_at,
}

DEFAULT_STAGES: list[tuple[str, str, bool, bool]] = [
    ("Prospecting", "0.10", False, False),
    ("Qualification", "0.25", False, False),
    ("Proposal", "0.50", False, False),
    ("Negotiation", "0.75", False, False),
    ("Closed Won", "1.00", True, False),
    ("Closed Lost", "0.00", False, True),
]


# --- Pipelines ---------------------------------------------------------------------------


def add_default_pipeline(session: AsyncSession, organization_id: uuid.UUID) -> Pipeline:
    """Every new organization starts with a standard B2B sales pipeline."""
    pipeline = Pipeline(
        id=uuid.uuid4(), organization_id=organization_id, name="Sales", is_default=True
    )
    session.add(pipeline)
    for position, (name, probability, won, lost) in enumerate(DEFAULT_STAGES):
        session.add(
            Stage(
                organization_id=organization_id,
                pipeline_id=pipeline.id,
                name=name,
                position=position,
                win_probability=Decimal(probability),
                is_won=won,
                is_lost=lost,
            )
        )
    return pipeline


async def _stages(session: AsyncSession, pipeline_id: uuid.UUID) -> list[Stage]:
    rows = await session.scalars(
        select(Stage).where(Stage.pipeline_id == pipeline_id).order_by(Stage.position)
    )
    return list(rows)


async def pipeline_out(session: AsyncSession, pipeline: Pipeline) -> PipelineOut:
    stages = await _stages(session, pipeline.id)
    return PipelineOut(
        id=pipeline.id,
        name=pipeline.name,
        is_default=pipeline.is_default,
        stages=[StageOut.model_validate(s) for s in stages],
    )


async def list_pipelines(session: AsyncSession, actor: User) -> list[PipelineOut]:
    rows = await session.scalars(
        select(Pipeline)
        .where(Pipeline.organization_id == actor.organization_id)
        .order_by(Pipeline.is_default.desc(), Pipeline.name)
    )
    return [await pipeline_out(session, p) for p in rows]


async def get_pipeline(
    session: AsyncSession, actor: User, pipeline_id: uuid.UUID | None
) -> Pipeline:
    query = select(Pipeline).where(Pipeline.organization_id == actor.organization_id)
    query = (
        query.where(Pipeline.id == pipeline_id)
        if pipeline_id
        else query.where(Pipeline.is_default.is_(True))
    )
    pipeline = (await session.scalars(query)).first()
    if pipeline is None:
        raise NotFoundError("Pipeline not found")
    return pipeline


async def create_pipeline(session: AsyncSession, actor: User, data: PipelineCreate) -> PipelineOut:
    require(actor, Permission.PIPELINES_MANAGE)
    if data.is_default:
        current = (
            await session.scalars(
                select(Pipeline).where(
                    Pipeline.organization_id == actor.organization_id, Pipeline.is_default.is_(True)
                )
            )
        ).first()
        if current is not None:
            current.is_default = False
            await session.flush()
    pipeline = Pipeline(
        id=uuid.uuid4(),
        organization_id=actor.organization_id,
        name=data.name,
        is_default=data.is_default,
    )
    session.add(pipeline)
    for position, stage in enumerate(data.stages):
        session.add(
            Stage(
                organization_id=actor.organization_id,
                pipeline_id=pipeline.id,
                position=position,
                **stage.model_dump(),
            )
        )
    try:
        await session.flush()
    except IntegrityError as exc:
        await session.rollback()
        raise ConflictError("A pipeline with this name already exists") from exc
    audit.record(
        session,
        organization_id=actor.organization_id,
        actor_id=actor.id,
        action="pipeline.created",
        entity_type="pipeline",
        entity_id=pipeline.id,
        after={"name": pipeline.name, "stages": [s.name for s in data.stages]},
    )
    await session.commit()
    return await pipeline_out(session, pipeline)


async def _stage_in_pipeline(
    session: AsyncSession, pipeline_id: uuid.UUID, stage_id: uuid.UUID
) -> Stage:
    stage = await session.get(Stage, stage_id)
    if stage is None or stage.pipeline_id != pipeline_id:
        raise NotFoundError("Stage not found in this pipeline")
    return stage


def _apply_stage(deal: Deal, stage: Stage, lost_reason: str | None, now: datetime) -> None:
    new_status = (
        DealStatus.WON if stage.is_won else DealStatus.LOST if stage.is_lost else DealStatus.OPEN
    )
    if new_status is DealStatus.LOST and not (lost_reason or deal.lost_reason):
        raise ConflictError("A lost_reason is required when moving a deal to a lost stage")
    deal.stage_id = stage.id
    if new_status is not deal.status:
        deal.closed_at = None if new_status is DealStatus.OPEN else now
    deal.status = new_status
    if new_status is DealStatus.LOST and lost_reason:
        deal.lost_reason = lost_reason
    elif new_status is not DealStatus.LOST:
        deal.lost_reason = None


# --- Deals -------------------------------------------------------------------------------


async def list_deals(
    session: AsyncSession,
    actor: User,
    *,
    limit: int,
    offset: int,
    q: str | None = None,
    sort: str | None = None,
    status: DealStatus | None = None,
    pipeline_id: uuid.UUID | None = None,
    stage_id: uuid.UUID | None = None,
    account_id: uuid.UUID | None = None,
    owner_id: uuid.UUID | None = None,
) -> tuple[list[Deal], int]:
    query = scoped_select(Deal, actor)
    if q:
        query = query.where(Deal.name.ilike(f"%{q}%"))
    for column, value in (
        (Deal.status, status),
        (Deal.pipeline_id, pipeline_id),
        (Deal.stage_id, stage_id),
        (Deal.account_id, account_id),
        (Deal.owner_id, owner_id),
    ):
        if value is not None:
            query = query.where(column == value)
    query = apply_sort(query, sort, SORTABLE, Deal.created_at.desc())
    return await paginate(session, query, limit, offset)


async def build_deal(session: AsyncSession, actor: User, data: DealCreate) -> Deal:
    """Validate and add a deal plus its first history row, without committing."""
    await get_optional_scoped(session, Account, actor, data.account_id)
    await get_optional_scoped(session, Contact, actor, data.contact_id)
    pipeline = await get_pipeline(session, actor, data.pipeline_id)
    if data.stage_id:
        stage = await _stage_in_pipeline(session, pipeline.id, data.stage_id)
    else:
        stage = (await _stages(session, pipeline.id))[0]
    owner_id = await resolve_owner(session, actor, data.owner_id)
    now = datetime.now(UTC)
    deal = Deal(
        organization_id=actor.organization_id,
        owner_id=owner_id,
        name=data.name,
        account_id=data.account_id,
        contact_id=data.contact_id,
        pipeline_id=pipeline.id,
        stage_id=stage.id,
        amount=data.amount or Decimal("0"),
        currency=data.currency or "USD",
        expected_close_date=data.expected_close_date,
        status=DealStatus.OPEN,
    )
    _apply_stage(deal, stage, None, now)
    session.add(deal)
    await session.flush()
    session.add(
        DealStageHistory(
            organization_id=actor.organization_id,
            deal_id=deal.id,
            from_stage_id=None,
            to_stage_id=stage.id,
            amount=deal.amount,
            changed_by_id=actor.id,
            changed_at=now,
        )
    )
    audit.record(
        session,
        organization_id=actor.organization_id,
        actor_id=actor.id,
        action="deal.created",
        entity_type="deal",
        entity_id=deal.id,
        after=snapshot(deal, AUDIT_FIELDS),
    )
    return deal


async def create_deal(session: AsyncSession, actor: User, data: DealCreate) -> Deal:
    deal = await build_deal(session, actor, data)
    await session.commit()
    await session.refresh(deal)
    return deal


async def update_deal(
    session: AsyncSession, actor: User, deal_id: uuid.UUID, data: DealUpdate
) -> Deal:
    deal = await get_scoped(session, Deal, actor, deal_id)
    changes = data.model_dump(exclude_unset=True)
    if changes.get("account_id"):
        await get_scoped(session, Account, actor, changes["account_id"])
    if changes.get("contact_id"):
        await get_scoped(session, Contact, actor, changes["contact_id"])
    if "owner_id" in changes:
        changes["owner_id"] = await resolve_owner(session, actor, changes["owner_id"])
    if changes.get("amount") is None:
        changes.pop("amount", None)  # amount is NOT NULL; "null" means "leave unchanged"
    if changes.get("currency") is None:
        changes.pop("currency", None)
    before = snapshot(deal, AUDIT_FIELDS)
    for field, value in changes.items():
        setattr(deal, field, value)
    audit.record(
        session,
        organization_id=actor.organization_id,
        actor_id=actor.id,
        action="deal.updated",
        entity_type="deal",
        entity_id=deal.id,
        before=before,
        after=snapshot(deal, AUDIT_FIELDS),
    )
    await session.commit()
    await session.refresh(deal)
    return deal


async def move_stage(
    session: AsyncSession, actor: User, deal_id: uuid.UUID, data: MoveStage
) -> Deal:
    deal = await get_scoped(session, Deal, actor, deal_id)
    stage = await _stage_in_pipeline(session, deal.pipeline_id, data.stage_id)
    if stage.id == deal.stage_id:
        return deal
    before = snapshot(deal, AUDIT_FIELDS)
    from_stage_id = deal.stage_id
    now = datetime.now(UTC)
    _apply_stage(deal, stage, data.lost_reason, now)
    session.add(
        DealStageHistory(
            organization_id=actor.organization_id,
            deal_id=deal.id,
            from_stage_id=from_stage_id,
            to_stage_id=stage.id,
            amount=deal.amount,
            changed_by_id=actor.id,
            changed_at=now,
        )
    )
    audit.record(
        session,
        organization_id=actor.organization_id,
        actor_id=actor.id,
        action="deal.stage_changed",
        entity_type="deal",
        entity_id=deal.id,
        before=before,
        after=snapshot(deal, AUDIT_FIELDS),
    )
    await session.commit()
    await session.refresh(deal)
    return deal


async def stage_history(
    session: AsyncSession, actor: User, deal_id: uuid.UUID
) -> list[DealStageHistory]:
    deal = await get_scoped(session, Deal, actor, deal_id)
    rows = await session.scalars(
        select(DealStageHistory)
        .where(DealStageHistory.deal_id == deal.id)
        .order_by(DealStageHistory.changed_at, DealStageHistory.id)
    )
    return list(rows)


async def delete_deal(session: AsyncSession, actor: User, deal_id: uuid.UUID) -> None:
    require(actor, Permission.RECORDS_DELETE)
    deal = await get_scoped(session, Deal, actor, deal_id)
    deal.deleted_at = datetime.now(UTC)
    audit.record(
        session,
        organization_id=actor.organization_id,
        actor_id=actor.id,
        action="deal.deleted",
        entity_type="deal",
        entity_id=deal.id,
        before=snapshot(deal, AUDIT_FIELDS),
    )
    await session.commit()


BOARD_DEALS_PER_STAGE = 50


async def board(
    session: AsyncSession, actor: User, pipeline_id: uuid.UUID, owner_id: uuid.UUID | None = None
) -> PipelineBoard:
    """Stages with their deals and totals. Totals cover every visible deal in the stage;
    the deal list shows the most recently updated ones."""
    pipeline = await get_pipeline(session, actor, pipeline_id)
    stages = await _stages(session, pipeline.id)
    base = scoped_select(Deal, actor).where(Deal.pipeline_id == pipeline.id)
    if owner_id:
        base = base.where(Deal.owner_id == owner_id)
    totals_query = base.with_only_columns(
        Deal.stage_id, func.count(), func.coalesce(func.sum(Deal.amount), 0)
    ).group_by(Deal.stage_id)
    totals = {row[0]: (row[1], Decimal(row[2])) for row in await session.execute(totals_query)}
    columns: list[BoardColumn] = []
    for stage in stages:
        deals = await session.scalars(
            base.where(Deal.stage_id == stage.id)
            .order_by(Deal.updated_at.desc())
            .limit(BOARD_DEALS_PER_STAGE)
        )
        count, amount = totals.get(stage.id, (0, Decimal("0")))
        columns.append(
            BoardColumn(
                stage=StageOut.model_validate(stage),
                deals=[DealOut.model_validate(d) for d in deals],
                deal_count=count,
                total_amount=amount,
                weighted_amount=(amount * stage.win_probability).quantize(Decimal("0.01")),
            )
        )
    return PipelineBoard(pipeline=await pipeline_out(session, pipeline), columns=columns)

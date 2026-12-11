"""Sales reports and the pipeline-weighted forecast.

Every query goes through the same visibility rules as the record screens (organization +
owner scope), so a rep's reports cover their own records and a manager's cover their team.

Simplifications, stated so nobody mistakes them for features:
- Months and periods are in UTC. Organizations have no time zone setting yet.
- Amounts are summed as one currency. `currencies` in the summary lists what was found, so
  the UI can warn when an organization mixes them. There is no FX conversion.
"""

import uuid
from collections import defaultdict
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from decimal import Decimal
from typing import Any

from sqlalchemy import ColumnElement, Date, cast, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import AppError, NotFoundError
from app.core.permissions import owner_scope
from app.modules.activities.models import Activity
from app.modules.deals.models import Deal, DealStageHistory, DealStatus, Pipeline, Stage
from app.modules.leads.models import Lead, LeadStatus
from app.modules.reports import schemas
from app.modules.users.models import User

COMMIT_THRESHOLD = Decimal("0.75")
MAX_PERIOD_DAYS = 3 * 366


class InvalidPeriodError(AppError):
    status_code = 422
    title = "Invalid period"


@dataclass(frozen=True)
class DateRange:
    start: date
    end: date  # inclusive

    @property
    def start_at(self) -> datetime:
        return datetime.combine(self.start, time.min, UTC)

    @property
    def end_at(self) -> datetime:
        """Exclusive upper bound."""
        return datetime.combine(self.end + timedelta(days=1), time.min, UTC)

    @property
    def days(self) -> int:
        return (self.end - self.start).days + 1

    def previous(self) -> "DateRange":
        end = self.start - timedelta(days=1)
        return DateRange(end - timedelta(days=self.days - 1), end)

    def out(self) -> schemas.Period:
        return schemas.Period(start=self.start, end=self.end)


def today() -> date:
    return datetime.now(UTC).date()


def resolve_period(start: date | None, end: date | None, default_days: int = 90) -> DateRange:
    end = end or today()
    start = start or end - timedelta(days=default_days - 1)
    if start > end:
        raise InvalidPeriodError("start must be on or before end")
    if (end - start).days + 1 > MAX_PERIOD_DAYS:
        raise InvalidPeriodError("Periods are limited to 3 years")
    return DateRange(start, end)


def _money(value: Decimal | None) -> float:
    return float(round(value or Decimal("0"), 2))


def _ratio(part: int, whole: int) -> float | None:
    return round(part / whole, 4) if whole else None


def _deal_scope(actor: User) -> tuple[ColumnElement[bool], ...]:
    return (
        Deal.organization_id == actor.organization_id,
        Deal.deleted_at.is_(None),
        owner_scope(actor, Deal.owner_id),
    )


def _lead_scope(actor: User) -> tuple[ColumnElement[bool], ...]:
    return (
        Lead.organization_id == actor.organization_id,
        Lead.deleted_at.is_(None),
        owner_scope(actor, Lead.owner_id),
    )


def _closed_in(period: DateRange) -> tuple[ColumnElement[bool], ...]:
    return (Deal.closed_at >= period.start_at, Deal.closed_at < period.end_at)


def _month(value: date) -> date:
    return value.replace(day=1)


def _next_month(value: date) -> date:
    return (value.replace(day=28) + timedelta(days=4)).replace(day=1)


def _months(start: date, end: date) -> list[date]:
    months, current = [], _month(start)
    while current <= end:
        months.append(current)
        current = _next_month(current)
    return months


def _utc_month(column: Any) -> Any:
    return cast(func.date_trunc("month", func.timezone("UTC", column)), Date)


# --- Summary ---------------------------------------------------------------------------


async def _figures(session: AsyncSession, actor: User, period: DateRange) -> schemas.SummaryFigures:
    won_count, won_sum, cycle_seconds = (
        await session.execute(
            select(
                func.count(),
                func.sum(Deal.amount),
                func.avg(func.extract("epoch", Deal.closed_at - Deal.created_at)),
            ).where(*_deal_scope(actor), Deal.status == DealStatus.WON, *_closed_in(period))
        )
    ).one()
    lost_count = await session.scalar(
        select(func.count()).where(
            *_deal_scope(actor), Deal.status == DealStatus.LOST, *_closed_in(period)
        )
    )
    new_leads, converted = (
        await session.execute(
            select(
                func.count(),
                func.count().filter(Lead.status == LeadStatus.CONVERTED),
            ).where(
                *_lead_scope(actor),
                Lead.created_at >= period.start_at,
                Lead.created_at < period.end_at,
            )
        )
    ).one()
    lost = lost_count or 0
    return schemas.SummaryFigures(
        won_revenue=_money(won_sum),
        won_deals=won_count,
        lost_deals=lost,
        win_rate=_ratio(won_count, won_count + lost),
        avg_deal_size=_money(won_sum / won_count) if won_count else None,
        avg_sales_cycle_days=round(float(cycle_seconds) / 86400, 1)
        if cycle_seconds is not None
        else None,
        new_leads=new_leads,
        converted_leads=converted,
        lead_conversion_rate=_ratio(converted, new_leads),
    )


async def summary(session: AsyncSession, actor: User, period: DateRange) -> schemas.Summary:
    open_count, open_sum, weighted = (
        await session.execute(
            select(
                func.count(),
                func.sum(Deal.amount),
                func.sum(Deal.amount * Stage.win_probability),
            )
            .join(Stage, Stage.id == Deal.stage_id)
            .where(*_deal_scope(actor), Deal.status == DealStatus.OPEN)
        )
    ).one()
    currencies = (
        await session.scalars(
            select(Deal.currency).distinct().where(*_deal_scope(actor)).order_by(Deal.currency)
        )
    ).all()
    previous = period.previous()
    return schemas.Summary(
        period=period.out(),
        previous_period=previous.out(),
        current=await _figures(session, actor, period),
        previous=await _figures(session, actor, previous),
        open_deals=open_count,
        open_pipeline=_money(open_sum),
        weighted_pipeline=_money(weighted),
        currencies=list(currencies),
    )


# --- Revenue by month ------------------------------------------------------------------


async def revenue(session: AsyncSession, actor: User, period: DateRange) -> schemas.RevenueReport:
    month = _utc_month(Deal.closed_at)
    rows = await session.execute(
        select(month, Deal.status, func.count(), func.sum(Deal.amount))
        .where(
            *_deal_scope(actor),
            Deal.status.in_((DealStatus.WON, DealStatus.LOST)),
            *_closed_in(period),
        )
        .group_by(month, Deal.status)
    )
    by_month: dict[date, dict[str, Any]] = defaultdict(
        lambda: {"won_revenue": Decimal("0"), "won_deals": 0, "lost_deals": 0}
    )
    for when, status, count, total in rows:
        if status is DealStatus.WON:
            by_month[when]["won_revenue"] = total
            by_month[when]["won_deals"] = count
        else:
            by_month[when]["lost_deals"] = count
    return schemas.RevenueReport(
        period=period.out(),
        months=[
            schemas.RevenueMonth(
                month=m,
                won_revenue=_money(by_month[m]["won_revenue"]),
                won_deals=by_month[m]["won_deals"],
                lost_deals=by_month[m]["lost_deals"],
            )
            for m in _months(period.start, period.end)
        ],
    )


# --- Funnel ----------------------------------------------------------------------------


async def funnel(
    session: AsyncSession, actor: User, period: DateRange, pipeline_id: uuid.UUID | None
) -> schemas.FunnelReport:
    """How far deals created in the period got, stage by stage.

    A deal "reached" a stage if it was ever in that stage or a later open stage (stage
    history plus its current stage), and a won deal reached every open stage. Comparing
    the historical win rate with each stage's configured probability shows whether the
    probabilities that drive the forecast are realistic.
    """
    query = select(Pipeline).where(Pipeline.organization_id == actor.organization_id)
    query = (
        query.where(Pipeline.id == pipeline_id)
        if pipeline_id
        else query.where(Pipeline.is_default.is_(True))
    )
    pipeline = (await session.scalars(query)).first()
    if pipeline is None:
        raise NotFoundError("Pipeline not found")
    stages = (
        await session.scalars(
            select(Stage).where(Stage.pipeline_id == pipeline.id).order_by(Stage.position)
        )
    ).all()
    open_stages = [s for s in stages if not s.is_won and not s.is_lost]
    position = {s.id: s.position for s in open_stages}

    deal_filter = (
        *_deal_scope(actor),
        Deal.pipeline_id == pipeline.id,
        Deal.created_at >= period.start_at,
        Deal.created_at < period.end_at,
    )
    deals = (
        await session.execute(select(Deal.id, Deal.status, Deal.stage_id).where(*deal_filter))
    ).all()
    history = await session.execute(
        select(DealStageHistory.deal_id, DealStageHistory.to_stage_id).where(
            DealStageHistory.deal_id.in_(select(Deal.id).where(*deal_filter))
        )
    )
    visited: dict[uuid.UUID, set[uuid.UUID]] = defaultdict(set)
    for deal_id, stage_id in history:
        visited[deal_id].add(stage_id)

    top = max((s.position for s in open_stages), default=-1)
    furthest: list[tuple[int, DealStatus]] = []
    for deal_id, status, stage_id in deals:
        if status is DealStatus.WON:
            furthest.append((top, status))
            continue
        positions = [position[s] for s in visited[deal_id] | {stage_id} if s in position]
        furthest.append((max(positions, default=-1), status))

    rows = []
    for stage in open_stages:
        outcomes = [status for best, status in furthest if best >= stage.position]
        won = sum(1 for status in outcomes if status is DealStatus.WON)
        closed = sum(1 for status in outcomes if status is not DealStatus.OPEN)
        rows.append(
            schemas.FunnelStage(
                stage_id=str(stage.id),
                name=stage.name,
                position=stage.position,
                configured_probability=float(stage.win_probability),
                reached=len(outcomes),
                closed_after_reaching=closed,
                historical_win_rate=_ratio(won, closed),
            )
        )
    statuses = [status for _, status in furthest]
    return schemas.FunnelReport(
        period=period.out(),
        pipeline_id=str(pipeline.id),
        pipeline_name=pipeline.name,
        deals=len(statuses),
        won=statuses.count(DealStatus.WON),
        lost=statuses.count(DealStatus.LOST),
        stages=rows,
    )


# --- Leads by source -------------------------------------------------------------------


async def leads_by_source(
    session: AsyncSession, actor: User, period: DateRange
) -> schemas.SourceReport:
    rows = await session.execute(
        select(
            Lead.source,
            func.count(),
            func.count().filter(Lead.status == LeadStatus.CONVERTED),
            func.sum(Deal.amount).filter(Deal.status == DealStatus.WON),
        )
        .outerjoin(Deal, (Deal.id == Lead.converted_deal_id) & Deal.deleted_at.is_(None))
        .where(
            *_lead_scope(actor),
            Lead.created_at >= period.start_at,
            Lead.created_at < period.end_at,
        )
        .group_by(Lead.source)
        .order_by(func.count().desc(), Lead.source)
    )
    return schemas.SourceReport(
        period=period.out(),
        sources=[
            schemas.SourceRow(
                source=source.value,
                leads=leads,
                converted=converted,
                conversion_rate=_ratio(converted, leads),
                won_revenue=_money(won),
            )
            for source, leads, converted, won in rows
        ],
    )


# --- Rep performance -------------------------------------------------------------------


async def rep_performance(
    session: AsyncSession, actor: User, period: DateRange
) -> schemas.RepReport:
    users = (
        await session.execute(
            select(User.id, User.full_name, User.is_active).where(
                User.organization_id == actor.organization_id, owner_scope(actor, User.id)
            )
        )
    ).all()
    stats: dict[uuid.UUID, dict[str, Any]] = defaultdict(dict)

    for owner, count, total, weighted in await session.execute(
        select(
            Deal.owner_id,
            func.count(),
            func.sum(Deal.amount),
            func.sum(Deal.amount * Stage.win_probability),
        )
        .join(Stage, Stage.id == Deal.stage_id)
        .where(*_deal_scope(actor), Deal.status == DealStatus.OPEN)
        .group_by(Deal.owner_id)
    ):
        stats[owner].update(open_deals=count, open_pipeline=total, weighted=weighted)

    for owner, status, count, total in await session.execute(
        select(Deal.owner_id, Deal.status, func.count(), func.sum(Deal.amount))
        .where(
            *_deal_scope(actor),
            Deal.status.in_((DealStatus.WON, DealStatus.LOST)),
            *_closed_in(period),
        )
        .group_by(Deal.owner_id, Deal.status)
    ):
        stats[owner][status.value] = (count, total)

    for owner, count in await session.execute(
        select(Activity.owner_id, func.count())
        .where(
            Activity.organization_id == actor.organization_id,
            Activity.deleted_at.is_(None),
            owner_scope(actor, Activity.owner_id),
            Activity.occurred_at >= period.start_at,
            Activity.occurred_at < period.end_at,
        )
        .group_by(Activity.owner_id)
    ):
        stats[owner]["activities"] = count

    reps = []
    for user_id, name, active in users:
        s = stats.get(user_id, {})
        if not active and not s:
            continue
        won_count, won_total = s.get("won", (0, None))
        lost_count, _ = s.get("lost", (0, None))
        reps.append(
            schemas.RepRow(
                user_id=str(user_id),
                full_name=name,
                open_deals=s.get("open_deals", 0),
                open_pipeline=_money(s.get("open_pipeline")),
                weighted_pipeline=_money(s.get("weighted")),
                won_revenue=_money(won_total),
                won_deals=won_count,
                lost_deals=lost_count,
                win_rate=_ratio(won_count, won_count + lost_count),
                activities=s.get("activities", 0),
            )
        )
    reps.sort(key=lambda r: (-r.won_revenue, -r.weighted_pipeline, r.full_name))
    return schemas.RepReport(period=period.out(), reps=reps)


# --- Forecast --------------------------------------------------------------------------


async def forecast(session: AsyncSession, actor: User, months: int) -> schemas.ForecastReport:
    """Open pipeline by expected close month, weighted by stage probability.

    Deals whose expected close date has passed are kept in an "Overdue" bucket rather than
    silently counted in this month: they are the forecast's weakest numbers and need a rep
    to update the date or close the deal.
    """
    as_of = today()
    horizon = _months(as_of, as_of)
    while len(horizon) < months:
        horizon.append(_next_month(horizon[-1]))
    horizon_end = _next_month(horizon[-1])

    buckets: dict[str, dict[str, Any]] = {}

    def bucket(key: str, label: str, month: date | None) -> dict[str, Any]:
        return buckets.setdefault(
            key,
            {
                "key": key,
                "label": label,
                "month": month,
                "deals": 0,
                "pipeline": Decimal("0"),
                "weighted": Decimal("0"),
                "committed": Decimal("0"),
                "won": Decimal("0"),
            },
        )

    bucket("overdue", "Overdue", None)
    for m in horizon:
        bucket(m.isoformat(), m.strftime("%b %Y"), m)
    bucket("later", "Later", None)
    bucket("no_date", "No close date", None)

    rows = await session.execute(
        select(Deal.expected_close_date, Deal.amount, Stage.win_probability)
        .join(Stage, Stage.id == Deal.stage_id)
        .where(*_deal_scope(actor), Deal.status == DealStatus.OPEN)
    )
    for close_date, amount, probability in rows:
        if close_date is None:
            target = buckets["no_date"]
        elif close_date < as_of:
            target = buckets["overdue"]
        elif close_date >= horizon_end:
            target = buckets["later"]
        else:
            target = buckets[_month(close_date).isoformat()]
        target["deals"] += 1
        target["pipeline"] += amount
        target["weighted"] += amount * probability
        if probability >= COMMIT_THRESHOLD:
            target["committed"] += amount

    month = _utc_month(Deal.closed_at)
    for when, total in await session.execute(
        select(month, func.sum(Deal.amount))
        .where(
            *_deal_scope(actor),
            Deal.status == DealStatus.WON,
            Deal.closed_at >= datetime.combine(horizon[0], time.min, UTC),
            Deal.closed_at < datetime.combine(horizon_end, time.min, UTC),
        )
        .group_by(month)
    ):
        buckets[when.isoformat()]["won"] = total

    out = [
        schemas.ForecastBucket(
            **{
                **b,
                "pipeline": _money(b["pipeline"]),
                "weighted": _money(b["weighted"]),
                "committed": _money(b["committed"]),
                "won": _money(b["won"]),
            }
        )
        for b in buckets.values()
    ]
    return schemas.ForecastReport(
        as_of=as_of,
        commit_threshold=float(COMMIT_THRESHOLD),
        buckets=out,
        total_pipeline=round(sum(b.pipeline for b in out), 2),
        total_weighted=round(sum(b.weighted for b in out), 2),
        total_committed=round(sum(b.committed for b in out), 2),
    )

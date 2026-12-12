import uuid
from datetime import date
from typing import Annotated

from fastapi import APIRouter, Query

from app.core.deps import CurrentUser, SessionDep
from app.core.permissions import Permission
from app.modules.reports import schemas, service
from app.shared.crud import require

router = APIRouter(prefix="/reports", tags=["reports"])

Start = Annotated[date | None, Query(description="First day (inclusive). Default: 90 days ago.")]
End = Annotated[date | None, Query(description="Last day (inclusive). Default: today (UTC).")]


@router.get("/summary", response_model=schemas.Summary)
async def summary(
    actor: CurrentUser, session: SessionDep, start: Start = None, end: End = None
) -> schemas.Summary:
    """Headline KPIs for the period and the period before it, plus the open pipeline now."""
    return await service.summary(session, actor, service.resolve_period(start, end))


@router.get("/revenue", response_model=schemas.RevenueReport)
async def revenue(
    actor: CurrentUser, session: SessionDep, start: Start = None, end: End = None
) -> schemas.RevenueReport:
    """Won revenue and won/lost deal counts per calendar month (UTC)."""
    return await service.revenue(session, actor, service.resolve_period(start, end))


@router.get("/funnel", response_model=schemas.FunnelReport)
async def funnel(
    actor: CurrentUser,
    session: SessionDep,
    start: Start = None,
    end: End = None,
    pipeline_id: uuid.UUID | None = None,
) -> schemas.FunnelReport:
    """Stage-by-stage reach of deals created in the period, with historical win rates."""
    period = service.resolve_period(start, end)
    return await service.funnel(session, actor, period, pipeline_id)


@router.get("/leads-by-source", response_model=schemas.SourceReport)
async def leads_by_source(
    actor: CurrentUser, session: SessionDep, start: Start = None, end: End = None
) -> schemas.SourceReport:
    """Leads created in the period by source, how many converted, and the revenue won."""
    return await service.leads_by_source(session, actor, service.resolve_period(start, end))


@router.get("/rep-performance", response_model=schemas.RepReport)
async def rep_performance(
    actor: CurrentUser, session: SessionDep, start: Start = None, end: End = None
) -> schemas.RepReport:
    """Per-person pipeline, results and activity. Managers see their team, admins everyone."""
    require(actor, Permission.REPORTS_TEAM)
    return await service.rep_performance(session, actor, service.resolve_period(start, end))


@router.get("/forecast", response_model=schemas.ForecastReport)
async def forecast(
    actor: CurrentUser,
    session: SessionDep,
    months: Annotated[int, Query(ge=1, le=12)] = 6,
) -> schemas.ForecastReport:
    """Open pipeline by expected close month: best case, weighted and committed."""
    return await service.forecast(session, actor, months)

from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.activities.models import Activity, ActivityType
from app.modules.deals.models import Deal, DealStatus, Pipeline, Stage
from app.modules.leads.models import Lead, LeadSource, LeadStatus
from app.modules.reports import service as reports_service
from app.modules.users.models import User
from tests.conftest import Org, auth_headers

H = auth_headers
NOW = datetime.now(UTC)


async def _stages(session: AsyncSession, org: Org) -> dict[str, Stage]:
    pipeline = await session.scalar(
        select(Pipeline).where(Pipeline.organization_id == org.org.id, Pipeline.is_default)
    )
    assert pipeline is not None
    stages = await session.scalars(select(Stage).where(Stage.pipeline_id == pipeline.id))
    return {s.name: s for s in stages}


async def _deal(
    session: AsyncSession,
    owner: User,
    stage: Stage,
    amount: str,
    *,
    created_days_ago: float = 30,
    closed_days_ago: float | None = None,
    expected: date | None = None,
) -> Deal:
    status = DealStatus.WON if stage.is_won else DealStatus.LOST if stage.is_lost else None
    deal = Deal(
        organization_id=owner.organization_id,
        owner_id=owner.id,
        name="Deal",
        pipeline_id=stage.pipeline_id,
        stage_id=stage.id,
        amount=Decimal(amount),
        expected_close_date=expected,
        status=status or DealStatus.OPEN,
        closed_at=NOW - timedelta(days=closed_days_ago) if status else None,
        created_at=NOW - timedelta(days=created_days_ago),
    )
    session.add(deal)
    await session.flush()
    return deal


async def test_summary_kpis_follow_visibility_rules(
    client: AsyncClient, session: AsyncSession, acme: Org
) -> None:
    s = await _stages(session, acme)
    await _deal(
        session, acme.rep_a, s["Closed Won"], "1000", created_days_ago=30, closed_days_ago=10
    )
    await _deal(session, acme.rep_a, s["Closed Lost"], "800", closed_days_ago=5)
    await _deal(session, acme.rep_a, s["Proposal"], "2000")
    await _deal(session, acme.rep_b, s["Closed Won"], "3000", closed_days_ago=2)
    # Won 120 days ago: outside the default 90-day period, inside the previous one.
    await _deal(
        session, acme.rep_a, s["Closed Won"], "500", created_days_ago=130, closed_days_ago=120
    )

    rep = (await client.get("/api/v1/reports/summary", headers=H(acme.rep_a))).json()
    assert rep["current"]["won_revenue"] == 1000
    assert rep["current"]["won_deals"] == 1 and rep["current"]["lost_deals"] == 1
    assert rep["current"]["win_rate"] == 0.5
    assert rep["current"]["avg_sales_cycle_days"] == pytest.approx(20, abs=0.1)
    assert rep["previous"]["won_revenue"] == 500
    assert rep["open_pipeline"] == 2000 and rep["weighted_pipeline"] == 1000
    assert rep["currencies"] == ["USD"]

    manager = (await client.get("/api/v1/reports/summary", headers=H(acme.manager))).json()
    assert manager["current"]["won_revenue"] == 4000
    outsider = (await client.get("/api/v1/reports/summary", headers=H(acme.outsider))).json()
    assert outsider["current"]["won_revenue"] == 0 and outsider["current"]["win_rate"] is None


async def test_revenue_is_monthly_with_empty_months_filled(
    client: AsyncClient, session: AsyncSession, acme: Org
) -> None:
    s = await _stages(session, acme)
    await _deal(session, acme.rep_a, s["Closed Won"], "1000", closed_days_ago=1)
    await _deal(session, acme.rep_a, s["Closed Won"], "250.50", closed_days_ago=1)
    start = (NOW - timedelta(days=150)).date()
    body = (
        await client.get(
            "/api/v1/reports/revenue", params={"start": start.isoformat()}, headers=H(acme.rep_a)
        )
    ).json()
    months = body["months"]
    assert len(months) >= 5
    assert months[0]["month"] == start.replace(day=1).isoformat()
    latest = next(m for m in months if m["won_deals"])
    assert latest["won_revenue"] == 1250.5 and latest["won_deals"] == 2
    assert sum(m["won_deals"] for m in months) == 2


async def test_funnel_uses_stage_history(client: AsyncClient, acme: Org) -> None:
    pipelines = (await client.get("/api/v1/pipelines", headers=H(acme.rep_a))).json()
    stage = {s["name"]: s["id"] for s in next(p for p in pipelines if p["is_default"])["stages"]}

    async def deal_through(*names: str, reason: str | None = None) -> None:
        deal = (
            await client.post("/api/v1/deals", json={"name": "D"}, headers=H(acme.rep_a))
        ).json()
        for name in names:
            body: dict[str, str] = {"stage_id": stage[name]}
            if reason:
                body["lost_reason"] = reason
            r = await client.post(
                f"/api/v1/deals/{deal['id']}/move-stage", json=body, headers=H(acme.rep_a)
            )
            assert r.status_code == 200, r.text

    await deal_through("Closed Won")  # straight from Prospecting: still reached every stage
    await deal_through("Qualification", "Closed Lost", reason="No budget")
    await deal_through("Qualification", "Proposal")
    await deal_through()

    body = (await client.get("/api/v1/reports/funnel", headers=H(acme.rep_a))).json()
    assert (body["deals"], body["won"], body["lost"]) == (4, 1, 1)
    by_name = {row["name"]: row for row in body["stages"]}
    assert [row["name"] for row in body["stages"]] == [
        "Prospecting",
        "Qualification",
        "Proposal",
        "Negotiation",
    ]
    assert by_name["Prospecting"]["reached"] == 4
    assert by_name["Qualification"]["reached"] == 3
    assert by_name["Proposal"]["reached"] == 2
    assert by_name["Negotiation"]["reached"] == 1
    assert by_name["Prospecting"]["historical_win_rate"] == 0.5
    assert by_name["Proposal"]["historical_win_rate"] == 1.0
    assert by_name["Proposal"]["configured_probability"] == 0.5

    manager = (await client.get("/api/v1/reports/funnel", headers=H(acme.outsider))).json()
    assert manager["deals"] == 0 and manager["stages"][0]["historical_win_rate"] is None


async def test_leads_by_source_counts_conversions_and_revenue(
    client: AsyncClient, session: AsyncSession, acme: Org
) -> None:
    s = await _stages(session, acme)
    won = await _deal(session, acme.rep_a, s["Closed Won"], "5000", closed_days_ago=1)
    for source, converted in (
        (LeadSource.REFERRAL, True),
        (LeadSource.REFERRAL, False),
        (LeadSource.WEBSITE, False),
    ):
        lead = Lead(
            organization_id=acme.org.id,
            owner_id=acme.rep_a.id,
            first_name="L",
            last_name="X",
            source=source,
            status=LeadStatus.CONVERTED if converted else LeadStatus.NEW,
            converted_at=NOW if converted else None,
            converted_deal_id=won.id if converted else None,
        )
        session.add(lead)
    await session.flush()

    rows = (await client.get("/api/v1/reports/leads-by-source", headers=H(acme.rep_a))).json()
    by_source = {r["source"]: r for r in rows["sources"]}
    assert by_source["referral"] == {
        "source": "referral",
        "leads": 2,
        "converted": 1,
        "conversion_rate": 0.5,
        "won_revenue": 5000.0,
    }
    assert by_source["website"]["conversion_rate"] == 0
    assert rows["sources"][0]["source"] == "referral"  # most leads first


async def test_rep_performance_is_for_managers_and_scoped(
    client: AsyncClient, session: AsyncSession, acme: Org
) -> None:
    s = await _stages(session, acme)
    await _deal(session, acme.rep_a, s["Closed Won"], "1000", closed_days_ago=1)
    await _deal(session, acme.rep_b, s["Negotiation"], "4000")
    session.add(
        Activity(
            organization_id=acme.org.id,
            owner_id=acme.rep_a.id,
            type=ActivityType.CALL,
            subject="Call",
            occurred_at=NOW,
            deal_id=(await _deal(session, acme.rep_a, s["Prospecting"], "10")).id,
        )
    )
    await session.flush()

    denied = await client.get("/api/v1/reports/rep-performance", headers=H(acme.rep_a))
    assert denied.status_code == 403

    team = (await client.get("/api/v1/reports/rep-performance", headers=H(acme.manager))).json()
    ids = {r["user_id"] for r in team["reps"]}
    assert ids == {str(acme.manager.id), str(acme.rep_a.id), str(acme.rep_b.id)}
    rows = {r["user_id"]: r for r in team["reps"]}
    assert rows[str(acme.rep_a.id)]["won_revenue"] == 1000
    assert rows[str(acme.rep_a.id)]["activities"] == 1
    assert rows[str(acme.rep_b.id)]["weighted_pipeline"] == 3000
    assert team["reps"][0]["user_id"] == str(acme.rep_a.id)  # ranked by won revenue

    everyone = (await client.get("/api/v1/reports/rep-performance", headers=H(acme.admin))).json()
    assert len(everyone["reps"]) == 5


async def test_forecast_buckets_by_expected_close_month(
    client: AsyncClient, session: AsyncSession, acme: Org, monkeypatch: pytest.MonkeyPatch
) -> None:
    as_of = NOW.date()
    monkeypatch.setattr(reports_service, "today", lambda: as_of)
    first = as_of.replace(day=1)
    next_month = (first + timedelta(days=32)).replace(day=1)
    s = await _stages(session, acme)
    rep = acme.rep_a
    await _deal(session, rep, s["Prospecting"], "1000", expected=as_of - timedelta(days=1))
    await _deal(session, rep, s["Negotiation"], "2000", expected=as_of)
    await _deal(session, rep, s["Proposal"], "4000", expected=next_month + timedelta(days=3))
    await _deal(session, rep, s["Proposal"], "500", expected=as_of + timedelta(days=400))
    await _deal(session, rep, s["Qualification"], "300")
    await _deal(session, rep, s["Closed Won"], "700", closed_days_ago=0)

    body = (
        await client.get("/api/v1/reports/forecast", params={"months": 3}, headers=H(rep))
    ).json()
    buckets = {b["key"]: b for b in body["buckets"]}
    assert [b["key"] for b in body["buckets"]][0] == "overdue"
    assert len(body["buckets"]) == 3 + 3
    assert buckets["overdue"]["pipeline"] == 1000 and buckets["overdue"]["weighted"] == 100
    this_month = buckets[first.isoformat()]
    assert this_month["committed"] == 2000 and this_month["weighted"] == 1500
    assert this_month["won"] == 700
    assert buckets[next_month.isoformat()]["weighted"] == 2000
    assert buckets["later"]["pipeline"] == 500
    assert buckets["no_date"]["pipeline"] == 300
    assert body["total_pipeline"] == 7800
    assert body["total_weighted"] == 100 + 1500 + 2000 + 250 + 75
    assert body["total_committed"] == 2000

    other = (await client.get("/api/v1/reports/forecast", headers=H(acme.rep_b))).json()
    assert other["total_pipeline"] == 0


async def test_invalid_periods_are_rejected(client: AsyncClient, acme: Org) -> None:
    backwards = await client.get(
        "/api/v1/reports/summary",
        params={"start": "2026-05-01", "end": "2026-04-01"},
        headers=H(acme.admin),
    )
    assert backwards.status_code == 422
    assert backwards.headers["content-type"].startswith("application/problem+json")
    too_long = await client.get(
        "/api/v1/reports/revenue",
        params={"start": "2020-01-01", "end": "2026-01-01"},
        headers=H(acme.admin),
    )
    assert too_long.status_code == 422
    months = await client.get(
        "/api/v1/reports/forecast", params={"months": 13}, headers=H(acme.admin)
    )
    assert months.status_code == 422
    anonymous = await client.get("/api/v1/reports/summary")
    assert anonymous.status_code == 401

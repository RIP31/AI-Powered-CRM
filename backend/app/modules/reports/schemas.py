from datetime import date

from pydantic import BaseModel


class Period(BaseModel):
    start: date
    end: date


class SummaryFigures(BaseModel):
    won_revenue: float
    won_deals: int
    lost_deals: int
    win_rate: float | None
    avg_deal_size: float | None
    avg_sales_cycle_days: float | None
    new_leads: int
    converted_leads: int
    lead_conversion_rate: float | None


class Summary(BaseModel):
    """Headline numbers for a period, with the previous period of the same length."""

    period: Period
    previous_period: Period
    current: SummaryFigures
    previous: SummaryFigures
    open_deals: int
    open_pipeline: float
    weighted_pipeline: float
    currencies: list[str]


class RevenueMonth(BaseModel):
    month: date
    won_revenue: float
    won_deals: int
    lost_deals: int


class RevenueReport(BaseModel):
    period: Period
    months: list[RevenueMonth]


class FunnelStage(BaseModel):
    stage_id: str
    name: str
    position: int
    configured_probability: float
    reached: int
    # Of the closed deals that reached this stage, the share that were won.
    closed_after_reaching: int
    historical_win_rate: float | None


class FunnelReport(BaseModel):
    period: Period
    pipeline_id: str
    pipeline_name: str
    deals: int
    won: int
    lost: int
    stages: list[FunnelStage]


class SourceRow(BaseModel):
    source: str
    leads: int
    converted: int
    conversion_rate: float | None
    won_revenue: float


class SourceReport(BaseModel):
    period: Period
    sources: list[SourceRow]


class RepRow(BaseModel):
    user_id: str
    full_name: str
    open_deals: int
    open_pipeline: float
    weighted_pipeline: float
    won_revenue: float
    won_deals: int
    lost_deals: int
    win_rate: float | None
    activities: int


class RepReport(BaseModel):
    period: Period
    reps: list[RepRow]


class ForecastBucket(BaseModel):
    """Open deals grouped by expected close date.

    pipeline: everything that could close (best case).
    weighted: amount x stage probability, the expected value.
    committed: deals in stages at or above the commit threshold.
    """

    key: str
    label: str
    month: date | None
    deals: int
    pipeline: float
    weighted: float
    committed: float
    won: float


class ForecastReport(BaseModel):
    as_of: date
    commit_threshold: float
    buckets: list[ForecastBucket]
    total_pipeline: float
    total_weighted: float
    total_committed: float

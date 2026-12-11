"""Score leads with the demo model and explain each score.

Explanations are model-agnostic: for each feature group (source, seniority, ...) we swap the
lead's values for those of a typical lead and see how far the probability moves. The biggest
moves, up or down, are the factors shown in the UI. Cheap enough to run inline: one predict call
of (1 + groups) rows per lead.
"""

import uuid
from collections.abc import Sequence
from datetime import UTC, datetime
from typing import Any

import numpy as np
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.activities.models import Activity
from app.modules.leads.models import Lead, LeadStatus
from app.modules.scoring.features import FEATURE_NAMES, GROUPS, extract, is_free_email, seniority
from app.modules.scoring.model_store import ScoringModel, load_model

TOP_FACTORS = 4
MIN_IMPACT = 1  # points; smaller moves are noise, not worth showing
SENIORITY_LABEL = {
    0: "no job title",
    1: "individual contributor",
    2: "manager",
    3: "director or VP",
    4: "C-level or founder",
}
_INDEX = {name: i for i, name in enumerate(FEATURE_NAMES)}


def _detail(group: str, lead: Lead, activity_count: int) -> str:
    match group:
        case "source":
            return lead.source.value.replace("_", " ").capitalize()
        case "priority":
            return f"{lead.priority.value.capitalize()} priority"
        case "seniority":
            level = seniority(lead.job_title)
            return f"{lead.job_title} ({SENIORITY_LABEL[level]})" if level else "No job title"
        case "email":
            if not lead.email:
                return "No email"
            return "Free email domain" if is_free_email(lead.email) else "Company email domain"
        case "phone":
            return "Has a phone number" if lead.phone else "No phone number"
        case "company":
            return "Company known" if lead.company_name else "No company name"
        case "value":
            return f"${lead.estimated_value:,.0f}" if lead.estimated_value else "No estimate"
        case "activity":
            return f"{activity_count} logged activit{'y' if activity_count == 1 else 'ies'}"
    return ""


def explain(
    model: ScoringModel, row: np.ndarray, lead: Lead, activity_count: int
) -> tuple[int, list[dict[str, Any]]]:
    variants = [row]
    for group in GROUPS:
        swapped = row.copy()
        idx = [_INDEX[c] for c in group.columns]
        swapped[idx] = model.reference[idx]
        variants.append(swapped)
    probs = model.predict(np.vstack(variants))
    score = round(float(probs[0]) * 100)
    factors: list[dict[str, Any]] = []
    for group, p_typical in zip(GROUPS, probs[1:], strict=True):
        impact = round((float(probs[0]) - float(p_typical)) * 100)
        if abs(impact) >= MIN_IMPACT:
            factors.append(
                {
                    "key": group.key,
                    "label": group.label,
                    "detail": _detail(group.key, lead, activity_count),
                    "impact": impact,
                }
            )
    factors.sort(key=lambda f: abs(f["impact"]), reverse=True)
    return score, factors[:TOP_FACTORS]


async def activity_counts(
    session: AsyncSession, lead_ids: Sequence[uuid.UUID]
) -> dict[uuid.UUID, int]:
    if not lead_ids:
        return {}
    rows = await session.execute(
        select(Activity.lead_id, func.count())
        .where(Activity.lead_id.in_(lead_ids), Activity.deleted_at.is_(None))
        .group_by(Activity.lead_id)
    )
    return {lead_id: count for lead_id, count in rows if lead_id is not None}


async def score_leads(session: AsyncSession, leads: Sequence[Lead]) -> int:
    """Score (or re-score) leads in place; the caller commits. Converted leads keep their last
    score. Returns how many were scored; 0 when no model is installed."""
    model = load_model()
    open_leads = [lead for lead in leads if lead.status is not LeadStatus.CONVERTED]
    if model is None or not open_leads:
        return 0
    counts = await activity_counts(session, [lead.id for lead in open_leads])
    now = datetime.now(UTC)
    for lead in open_leads:
        n = counts.get(lead.id, 0)
        score, factors = explain(model, np.array(extract(lead, n), dtype=float), lead, n)
        lead.score = score
        lead.score_factors = factors
        lead.scored_at = now
        lead.score_model_version = model.version
    return len(open_leads)


async def rescore_lead(session: AsyncSession, lead_id: uuid.UUID | None) -> None:
    """Re-score one lead after something it depends on (its activities) changed."""
    if lead_id is None:
        return
    lead = await session.get(Lead, lead_id)
    if lead is not None and lead.deleted_at is None:
        await score_leads(session, [lead])


async def rescore_organization(
    session: AsyncSession, organization_id: uuid.UUID, batch_size: int = 500
) -> int:
    total, last_id = 0, None
    while True:
        query = (
            select(Lead)
            .where(
                Lead.organization_id == organization_id,
                Lead.deleted_at.is_(None),
                Lead.status != LeadStatus.CONVERTED,
            )
            .order_by(Lead.id)
            .limit(batch_size)
        )
        if last_id is not None:
            query = query.where(Lead.id > last_id)
        batch = list(await session.scalars(query))
        if not batch:
            return total
        total += await score_leads(session, batch)
        last_id = batch[-1].id
        await session.flush()

"""AI email drafts for a lead, contact or deal the user can see."""

import logging
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime

from redis.asyncio import Redis
from redis.exceptions import RedisError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import InstrumentedAttribute

from app.core.config import get_settings
from app.core.exceptions import RateLimitedError
from app.modules.accounts.models import Account
from app.modules.activities.models import Activity
from app.modules.ai.prompts import SYSTEM, build_prompt
from app.modules.ai.providers import DraftRequest, EmailDraft, get_provider
from app.modules.audit import service as audit
from app.modules.contacts.models import Contact
from app.modules.deals.models import Deal, Stage
from app.modules.leads.models import Lead
from app.modules.users.models import User
from app.shared.crud import get_scoped

logger = logging.getLogger(__name__)
NOTES_LIMIT = 1000


@dataclass
class DraftResult:
    draft: EmailDraft
    provider: str
    model: str


async def _check_rate_limit(user_id: uuid.UUID) -> None:
    """At most AI_DRAFTS_PER_HOUR drafts per user per clock hour (caps provider spend).

    If Redis is down we let the request through and log it, rather than take the feature down.
    """
    settings = get_settings()
    key = f"ai:drafts:{user_id}:{datetime.now(UTC):%Y%m%d%H}"
    redis = Redis.from_url(settings.redis_url, socket_connect_timeout=1, socket_timeout=1)
    try:
        count = await redis.incr(key)
        if count == 1:
            await redis.expire(key, 3600)
    except RedisError:
        logger.warning("rate limit check skipped: redis unavailable")
        return
    finally:
        await redis.aclose()
    if count > settings.ai_drafts_per_hour:
        raise RateLimitedError(
            f"You've reached {settings.ai_drafts_per_hour} AI drafts this hour. Try again later."
        )


async def _recent_activity(
    session: AsyncSession, column: InstrumentedAttribute[uuid.UUID | None], record_id: uuid.UUID
) -> list[str]:
    rows = await session.scalars(
        select(Activity)
        .where(column == record_id, Activity.deleted_at.is_(None))
        .order_by(Activity.occurred_at.desc())
        .limit(5)
    )
    return [f"{a.occurred_at:%Y-%m-%d} {a.type.value}: {a.subject}" for a in rows]


async def _record_facts(
    session: AsyncSession, actor: User, entity_type: str, entity_id: uuid.UUID
) -> dict[str, str]:
    """The fields the model may use, from a record the actor is allowed to see (404 otherwise)."""
    facts: dict[str, str] = {}
    if entity_type == "lead":
        lead = await get_scoped(session, Lead, actor, entity_id)
        facts = {
            "first_name": lead.first_name,
            "last_name": lead.last_name,
            "job_title": lead.job_title or "",
            "company": lead.company_name or "",
            "lead_status": lead.status.value,
            "lead_source": lead.source.value,
            "notes": (lead.notes or "")[:NOTES_LIMIT],
        }
        activity = await _recent_activity(session, Activity.lead_id, lead.id)
    elif entity_type == "contact":
        contact = await get_scoped(session, Contact, actor, entity_id)
        account = await session.get(Account, contact.account_id) if contact.account_id else None
        facts = {
            "first_name": contact.first_name,
            "last_name": contact.last_name,
            "job_title": contact.job_title or "",
            "company": account.name if account else "",
        }
        activity = await _recent_activity(session, Activity.contact_id, contact.id)
    else:
        deal = await get_scoped(session, Deal, actor, entity_id)
        person = await session.get(Contact, deal.contact_id) if deal.contact_id else None
        account = await session.get(Account, deal.account_id) if deal.account_id else None
        stage = await session.get(Stage, deal.stage_id)
        facts = {
            "first_name": person.first_name if person else "",
            "last_name": person.last_name if person else "",
            "job_title": (person.job_title or "") if person else "",
            "company": account.name if account else "",
            "deal_name": deal.name,
            "deal_stage": stage.name if stage else "",
            "deal_amount": f"{deal.amount:,.2f} {deal.currency}",
            "expected_close_date": str(deal.expected_close_date or ""),
        }
        activity = await _recent_activity(session, Activity.deal_id, deal.id)
    if activity:
        facts["recent_activity"] = "; ".join(activity)
        # For the offline template: the last real conversation, not an earlier email we drafted.
        spoken = [a for a in activity if " email: " not in a]
        if spoken:
            facts["last_activity"] = spoken[0].split(": ", 1)[-1].rstrip(".!?")
    return facts


async def draft_email(
    session: AsyncSession,
    actor: User,
    *,
    entity_type: str,
    entity_id: uuid.UUID,
    purpose: str,
    tone: str,
    instructions: str | None,
) -> DraftResult:
    facts = await _record_facts(session, actor, entity_type, entity_id)
    await _check_rate_limit(actor.id)
    provider = get_provider()
    record = {k: v for k, v in facts.items() if k != "last_activity"}
    request = DraftRequest(
        system=SYSTEM,
        prompt=build_prompt(
            purpose=purpose,
            tone=tone,
            sender=actor.full_name,
            record=record,
            instructions=instructions,
        ),
        facts={
            **facts,
            "purpose": purpose,
            "sender": actor.full_name,
            "instructions": instructions or "",
        },
    )
    draft = await provider.draft_email(request)
    # Record that a draft was made and by which model; not its content.
    audit.record(
        session,
        organization_id=actor.organization_id,
        actor_id=actor.id,
        action="ai.email_drafted",
        entity_type=entity_type,
        entity_id=entity_id,
        after={
            "purpose": purpose,
            "tone": tone,
            "provider": provider.name,
            "model": provider.model,
        },
    )
    await session.commit()
    return DraftResult(draft, provider.name, provider.model)

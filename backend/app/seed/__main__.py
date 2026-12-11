"""Create a demo organization full of realistic, synthetic CRM data.

    uv run python -m app.seed                      # 400 leads, random password printed once
    uv run python -m app.seed --leads 2000 --org "Globex Demo" --seed 3
    DEMO_PASSWORD=... uv run python -m app.seed    # choose the password

Same seed, same data. Older leads are closed (converted into contacts, accounts and deals, or
marked unqualified) and newer ones are still open, scored by the demo model. Every name, email
and company is made up; emails use the reserved example.com domain.
"""

import argparse
import asyncio
import os
import random
import re
import secrets
from datetime import UTC, datetime, timedelta
from decimal import Decimal

from sqlalchemy import select

import app.models  # noqa: F401  (register every model with SQLAlchemy)
from app.core.db import SessionLocal
from app.core.permissions import Role
from app.core.security import hash_password
from app.modules.accounts.models import Account
from app.modules.activities.models import Activity, ActivityType
from app.modules.contacts.models import Contact
from app.modules.deals.models import Deal, DealStageHistory, DealStatus, Stage
from app.modules.deals.service import add_default_pipeline
from app.modules.leads.models import Lead, LeadStatus
from app.modules.organizations.models import Organization
from app.modules.scoring.service import score_leads
from app.modules.tasks.models import Task, TaskStatus
from app.modules.teams.models import Team
from app.modules.users.models import User
from app.shared.enums import Priority
from app.synthetic.leads import generate_leads

OPEN_WINDOW_DAYS = 45  # leads newer than this are still being worked
ACTIVITY_SUBJECTS = {
    ActivityType.CALL: ("Discovery call", "Follow-up call", "Pricing questions", "Intro call"),
    ActivityType.EMAIL: ("Sent case study", "Shared pricing", "Intro email", "Sent agenda"),
    ActivityType.MEETING: ("Product demo", "On-site visit", "Kick-off meeting"),
    ActivityType.NOTE: ("Budget confirmed for Q3", "Evaluating two vendors", "Needs IT sign-off"),
}
TASK_TITLES = (
    "Send proposal",
    "Book demo",
    "Follow up on pricing",
    "Call back",
    "Share case study",
)


def slug(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-") or "demo"


async def seed(org_name: str, n_leads: int, seed_value: int, password: str) -> dict[str, str]:
    rng = random.Random(seed_value)
    now = datetime.now(UTC)
    domain = f"{slug(org_name)}.example.com"
    async with SessionLocal() as session:
        if await session.scalar(select(User.id).where(User.email == f"admin@{domain}")):
            raise SystemExit(f"A demo organization using {domain} already exists.")

        org = Organization(name=org_name)
        session.add(org)
        await session.flush()
        pipeline = add_default_pipeline(session, org.id)
        await session.flush()
        stages = list(
            await session.scalars(
                select(Stage).where(Stage.pipeline_id == pipeline.id).order_by(Stage.position)
            )
        )
        open_stages = [s for s in stages if not (s.is_won or s.is_lost)]
        won_stage = next(s for s in stages if s.is_won)
        lost_stage = next(s for s in stages if s.is_lost)

        pw_hash = hash_password(password)

        def user(email: str, name: str, role: Role) -> User:
            u = User(
                organization_id=org.id,
                email=f"{email}@{domain}",
                full_name=name,
                password_hash=pw_hash,
                role=role,
            )
            session.add(u)
            return u

        admin = user("admin", "Ada Admin", Role.ADMIN)
        manager = user("manager", "Maya Manager", Role.MANAGER)
        reps = [
            user(f"rep{i}", n, Role.SALES_REP)
            for i, n in enumerate(("Ravi Rep", "Sam Seller", "Lena Lopez"), start=1)
        ]
        await session.flush()
        team = Team(organization_id=org.id, name="Field Sales", manager_id=manager.id)
        session.add(team)
        await session.flush()
        for u in (manager, *reps):
            u.team_id = team.id
        owners = [*reps, manager]

        accounts: dict[str, Account] = {}
        counts = {"leads": 0, "contacts": 0, "accounts": 0, "deals": 0, "activities": 0, "tasks": 0}
        open_leads: list[Lead] = []

        for s in generate_leads(n_leads, seed=seed_value):
            owner = rng.choice(owners)
            created = now - timedelta(days=rng.uniform(0, 300))
            is_open = (now - created).days < OPEN_WINDOW_DAYS
            if is_open:
                status = rng.choice((LeadStatus.NEW, LeadStatus.CONTACTED, LeadStatus.QUALIFIED))
            else:
                status = LeadStatus.CONVERTED if s.converted else LeadStatus.UNQUALIFIED
            lead = Lead(
                organization_id=org.id,
                owner_id=owner.id,
                first_name=s.first_name,
                last_name=s.last_name,
                email=s.email,
                phone=s.phone,
                company_name=s.company_name,
                job_title=s.job_title,
                source=s.source,
                priority=s.priority,
                estimated_value=s.estimated_value,
                # Converted is set once the contact and deal exist (DB check constraint).
                status=LeadStatus.QUALIFIED if status is LeadStatus.CONVERTED else status,
                created_at=created,
                updated_at=created,
            )
            session.add(lead)
            await session.flush()
            counts["leads"] += 1

            contact = account = deal = None
            if status is LeadStatus.CONVERTED:
                closed_at = created + timedelta(days=rng.uniform(5, 40))
                if s.company_name:
                    account = accounts.get(s.company_name)
                    if account is None:
                        city, country = s.city
                        account = Account(
                            organization_id=org.id,
                            owner_id=owner.id,
                            name=s.company_name,
                            industry=s.industry,
                            city=city,
                            country=country,
                            website=f"https://{slug(s.company_name)}.example.com",
                            employee_count=rng.choice((12, 45, 120, 380, 1500)),
                            created_at=closed_at,
                            updated_at=closed_at,
                        )
                        session.add(account)
                        await session.flush()
                        accounts[s.company_name] = account
                        counts["accounts"] += 1
                existing = (
                    await session.scalar(
                        select(Contact).where(
                            Contact.organization_id == org.id, Contact.email == s.email
                        )
                    )
                    if s.email
                    else None
                )
                contact = existing or Contact(
                    organization_id=org.id,
                    owner_id=owner.id,
                    first_name=s.first_name,
                    last_name=s.last_name,
                    email=s.email,
                    phone=s.phone,
                    job_title=s.job_title,
                    account_id=account.id if account else None,
                    created_at=closed_at,
                    updated_at=closed_at,
                )
                if existing is None:
                    session.add(contact)
                    await session.flush()
                    counts["contacts"] += 1

                outcome = rng.choices(("won", "lost", "open"), weights=(45, 25, 30))[0]
                stage = {"won": won_stage, "lost": lost_stage}.get(outcome) or rng.choice(
                    open_stages
                )
                deal_closed = closed_at + timedelta(days=rng.uniform(10, 60))
                finished = outcome != "open" and deal_closed < now
                if outcome != "open" and not finished:
                    stage = rng.choice(open_stages)
                amount = s.estimated_value or Decimal(rng.randrange(2_000, 80_000, 500))
                # Reps keep most open deals' close dates current; a few slip (the forecast
                # shows those as overdue).
                expected_close = deal_closed
                if not finished and deal_closed < now and rng.random() > 0.15:
                    expected_close = now + timedelta(days=rng.uniform(3, 150))
                deal = Deal(
                    organization_id=org.id,
                    owner_id=owner.id,
                    name=f"{s.company_name or s.last_name} deal",
                    account_id=account.id if account else None,
                    contact_id=contact.id,
                    pipeline_id=pipeline.id,
                    stage_id=stage.id,
                    amount=amount,
                    expected_close_date=expected_close.date(),
                    status=DealStatus(outcome) if finished else DealStatus.OPEN,
                    closed_at=deal_closed if finished else None,
                    lost_reason=rng.choice(("Chose a competitor", "No budget", "Went quiet"))
                    if finished and outcome == "lost"
                    else None,
                    created_at=closed_at,
                    updated_at=deal_closed if finished else closed_at,
                )
                session.add(deal)
                await session.flush()
                # Walk the deal through the board so funnel and win-rate reports have a
                # realistic history: open deals pass every stage up to their current one,
                # won deals pass them all, lost deals drop out somewhere along the way.
                if stage is won_stage:
                    path = [*open_stages, won_stage]
                elif stage is lost_stage:
                    path = [*open_stages[: rng.randint(1, len(open_stages))], lost_stage]
                else:
                    path = open_stages[: open_stages.index(stage) + 1]
                path_end = deal_closed if finished else closed_at + (now - closed_at) * 0.8
                step = (path_end - closed_at) / max(len(path) - 1, 1)
                previous = None
                for index, visited in enumerate(path):
                    session.add(
                        DealStageHistory(
                            organization_id=org.id,
                            deal_id=deal.id,
                            from_stage_id=previous.id if previous else None,
                            to_stage_id=visited.id,
                            amount=amount,
                            changed_by_id=owner.id,
                            changed_at=closed_at + step * index,
                        )
                    )
                    previous = visited
                counts["deals"] += 1
                lead.status = LeadStatus.CONVERTED
                lead.converted_at = closed_at
                lead.converted_contact_id = contact.id
                lead.converted_account_id = account.id if account else None
                lead.converted_deal_id = deal.id

            span = max((now - created).total_seconds(), 3600)
            for _ in range(s.activity_count):
                kind = rng.choices(list(ACTIVITY_SUBJECTS), weights=(40, 35, 10, 15))[0]
                when = created + timedelta(seconds=rng.uniform(0, span))
                session.add(
                    Activity(
                        organization_id=org.id,
                        owner_id=owner.id,
                        type=kind,
                        subject=rng.choice(ACTIVITY_SUBJECTS[kind]),
                        occurred_at=when,
                        duration_minutes=rng.choice((15, 30, 45))
                        if kind is not ActivityType.NOTE
                        else None,
                        lead_id=lead.id,
                        contact_id=contact.id if contact else None,
                        account_id=account.id if account else None,
                        deal_id=deal.id if deal else None,
                    )
                )
                counts["activities"] += 1

            if is_open:
                open_leads.append(lead)
                if rng.random() < 0.35:
                    due = now + timedelta(days=rng.uniform(-5, 10))
                    done = due < now and rng.random() < 0.5
                    session.add(
                        Task(
                            organization_id=org.id,
                            assignee_id=owner.id,
                            created_by_id=owner.id,
                            title=f"{rng.choice(TASK_TITLES)}: {s.first_name} {s.last_name}",
                            due_at=due,
                            priority=rng.choice(list(Priority)),
                            lead_id=lead.id,
                            status=TaskStatus.COMPLETED if done else TaskStatus.OPEN,
                            completed_at=due if done else None,
                        )
                    )
                    counts["tasks"] += 1

        await session.flush()
        scored = await score_leads(session, open_leads)
        await session.commit()
    return {
        "organization": org_name,
        "admin login": f"admin@{domain}",
        "other logins": f"manager@{domain}, rep1@{domain}, rep2@{domain}, rep3@{domain}",
        **{k: str(v) for k, v in counts.items()},
        "open leads scored": str(scored),
        "admin id": str(admin.id),
    }


def main() -> None:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--org", default="Northwind Demo")
    parser.add_argument("--leads", type=int, default=400)
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()
    password = os.environ.get("DEMO_PASSWORD") or secrets.token_urlsafe(12)
    if len(password) < 12:
        raise SystemExit("DEMO_PASSWORD must be at least 12 characters")
    summary = asyncio.run(seed(args.org, args.leads, args.seed, password))
    width = max(map(len, summary))
    for key, value in summary.items():
        print(f"{key:>{width}}: {value}")
    if not os.environ.get("DEMO_PASSWORD"):
        print(f"{'password':>{width}}: {password}   (shown once; set DEMO_PASSWORD to choose)")


if __name__ == "__main__":
    main()

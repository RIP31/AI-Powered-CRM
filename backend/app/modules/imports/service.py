"""Import leads from CSV: validate everything, report every problem, create the valid rows.

Dry run validates and reports without writing anything, so the UI can show a preview first.
Duplicates (same email as a live lead in the organization, or repeated in the file) are skipped
and reported rather than imported twice.
"""

import uuid
from dataclasses import dataclass, field

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import NotFoundError, PermissionDeniedError
from app.core.permissions import Permission
from app.modules.audit import service as audit
from app.modules.imports.csv_leads import ParseResult, RowError
from app.modules.leads.models import Lead
from app.modules.leads.schemas import LeadCreate
from app.modules.scoring.service import score_leads
from app.modules.users.models import User
from app.shared.crud import require, resolve_owner


@dataclass
class ImportReport:
    dry_run: bool
    total_rows: int
    valid_rows: int
    created: int
    skipped: int
    errors: list[RowError]
    ignored_columns: list[str]
    preview: list[LeadCreate] = field(default_factory=list)
    lead_ids: list[uuid.UUID] = field(default_factory=list)


async def import_leads(
    session: AsyncSession, actor: User, parsed: ParseResult, *, dry_run: bool, filename: str
) -> ImportReport:
    require(actor, Permission.DATA_IMPORT)
    errors = list(parsed.errors)

    emails = {r.data.email for r in parsed.rows if r.data.email}
    existing = set()
    if emails:
        existing = set(
            await session.scalars(
                select(func.lower(Lead.email)).where(
                    Lead.organization_id == actor.organization_id,
                    Lead.deleted_at.is_(None),
                    func.lower(Lead.email).in_(emails),
                )
            )
        )
    owner_emails = {r.owner_email for r in parsed.rows if r.owner_email}
    owners: dict[str, uuid.UUID] = {}
    if owner_emails:
        rows = await session.execute(
            select(func.lower(User.email), User.id).where(
                User.organization_id == actor.organization_id,
                func.lower(User.email).in_(owner_emails),
            )
        )
        owners = {email: user_id for email, user_id in rows}

    to_create: list[tuple[LeadCreate, uuid.UUID]] = []
    seen: set[str] = set()
    for row in parsed.rows:
        email = row.data.email
        if email and email in existing:
            errors.append(RowError(row.row, "email", "A lead with this email already exists"))
            continue
        if email and email in seen:
            errors.append(RowError(row.row, "email", "Duplicate email earlier in this file"))
            continue
        owner_id: uuid.UUID | None = None
        if row.owner_email:
            owner_id = owners.get(row.owner_email)
            if owner_id is None:
                errors.append(RowError(row.row, "owner_email", "No user with this email"))
                continue
        try:
            owner_id = await resolve_owner(session, actor, owner_id)
        except (PermissionDeniedError, NotFoundError) as exc:
            errors.append(RowError(row.row, "owner_email", exc.detail))
            continue
        if email:
            seen.add(email)
        to_create.append((row.data, owner_id))

    errors.sort(key=lambda e: e.row)
    report = ImportReport(
        dry_run=dry_run,
        total_rows=parsed.total_rows,
        valid_rows=len(to_create),
        created=0,
        skipped=parsed.total_rows - len(to_create),
        errors=errors,
        ignored_columns=parsed.ignored_columns,
        preview=[data for data, _ in to_create[:5]],
    )
    if dry_run or not to_create:
        return report

    leads = [
        Lead(
            organization_id=actor.organization_id,
            owner_id=owner_id,
            **data.model_dump(exclude={"owner_id"}),
        )
        for data, owner_id in to_create
    ]
    session.add_all(leads)
    await session.flush()
    await score_leads(session, leads)
    # One audit entry for the batch; per-row entries would swamp the log.
    audit.record(
        session,
        organization_id=actor.organization_id,
        actor_id=actor.id,
        action="leads.imported",
        entity_type="import",
        entity_id=None,
        after={"file": filename, "created": len(leads), "skipped": report.skipped},
    )
    await session.commit()
    report.created = len(leads)
    report.lead_ids = [lead.id for lead in leads]
    return report

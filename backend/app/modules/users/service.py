"""User directory, profile updates and invitations, all scoped by role."""

import uuid
from datetime import UTC, datetime, timedelta
from urllib.parse import quote

from sqlalchemy import Select, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.exceptions import ConflictError, NotFoundError, PermissionDeniedError
from app.core.permissions import Role, owner_scope
from app.core.security import generate_opaque_token, hash_token
from app.modules.audit import service as audit
from app.modules.auth.models import Invitation
from app.modules.auth.service import get_user_by_email
from app.modules.mail import service as mail
from app.modules.mail import templates
from app.modules.organizations.models import Organization
from app.modules.teams.models import Team
from app.modules.users.models import User
from app.modules.users.schemas import InvitationCreate, UserUpdate


def _visible_users(actor: User) -> Select[User]:
    return select(User).where(
        User.organization_id == actor.organization_id, owner_scope(actor, User.id)
    )


async def list_users(
    session: AsyncSession, actor: User, *, limit: int, offset: int, q: str | None = None
) -> tuple[list[User], int]:
    query = _visible_users(actor)
    if q:
        pattern = f"%{q.lower()}%"
        query = query.where(
            func.lower(User.full_name).like(pattern) | func.lower(User.email).like(pattern)
        )
    total = await session.scalar(select(func.count()).select_from(query.subquery()))
    rows = await session.scalars(query.order_by(User.full_name).limit(limit).offset(offset))
    return list(rows), total or 0


async def get_user(session: AsyncSession, actor: User, user_id: uuid.UUID) -> User:
    # Users outside the actor's scope get 404, not 403, so their existence is not revealed.
    user = (await session.scalars(_visible_users(actor).where(User.id == user_id))).first()
    if user is None:
        raise NotFoundError("User not found")
    return user


async def _ensure_team_in_org(
    session: AsyncSession, team_id: uuid.UUID | None, organization_id: uuid.UUID
) -> None:
    if team_id is None:
        return
    team = await session.get(Team, team_id)
    if team is None or team.organization_id != organization_id:
        raise NotFoundError("Team not found")


def _snapshot(user: User) -> dict[str, object]:
    return {
        "full_name": user.full_name,
        "role": user.role.value,
        "team_id": str(user.team_id) if user.team_id else None,
        "is_active": user.is_active,
        "email_task_reminders": user.email_task_reminders,
    }


async def update_user(
    session: AsyncSession, actor: User, user_id: uuid.UUID, data: UserUpdate
) -> User:
    target = await get_user(session, actor, user_id)
    changes = data.model_dump(exclude_unset=True)
    if "email_task_reminders" in changes and target.id != actor.id:
        raise PermissionDeniedError("Only the user can change their email preferences")
    if actor.role is not Role.ADMIN:
        if target.id != actor.id or set(changes) - {"full_name", "email_task_reminders"}:
            raise PermissionDeniedError("You can only change your own name and preferences")
    elif target.id == actor.id and (
        ("role" in changes and changes["role"] is not Role.ADMIN)
        or changes.get("is_active") is False
    ):
        raise ConflictError("Admins cannot demote or deactivate themselves")
    if "team_id" in changes:
        await _ensure_team_in_org(session, changes["team_id"], actor.organization_id)

    before = _snapshot(target)
    for field, value in changes.items():
        setattr(target, field, value)
    audit.record(
        session,
        organization_id=actor.organization_id,
        actor_id=actor.id,
        action="user.updated",
        entity_type="user",
        entity_id=target.id,
        before=before,
        after=_snapshot(target),
    )
    await session.commit()
    await session.refresh(target)
    return target


async def create_invitation(
    session: AsyncSession, actor: User, data: InvitationCreate
) -> tuple[Invitation, str]:
    if await get_user_by_email(session, data.email):
        raise ConflictError("A user with this email already exists")
    await _ensure_team_in_org(session, data.team_id, actor.organization_id)
    raw_token = generate_opaque_token()
    invitation = Invitation(
        organization_id=actor.organization_id,
        email=data.email,
        role=data.role,
        team_id=data.team_id,
        token_hash=hash_token(raw_token),
        invited_by_id=actor.id,
        expires_at=datetime.now(UTC) + timedelta(hours=get_settings().invitation_ttl_hours),
    )
    session.add(invitation)
    await session.flush()
    audit.record(
        session,
        organization_id=actor.organization_id,
        actor_id=actor.id,
        action="invitation.created",
        entity_type="invitation",
        entity_id=invitation.id,
        after={"email": data.email, "role": data.role.value},
    )
    organization = await session.get(Organization, actor.organization_id)
    subject, body = templates.invitation(
        inviter=actor.full_name,
        organization=organization.name if organization else "your team",
        role=data.role.value.replace("_", " "),
        url=templates.link(f"/accept-invitation?token={quote(raw_token)}"),
        expires_at=invitation.expires_at,
    )
    mail.queue_email(
        session,
        organization_id=actor.organization_id,
        to=data.email,
        subject=subject,
        body=body,
        kind="invitation",
        reply_to=actor.email,
        sensitive=True,  # the link signs someone into the organization
        created_by_id=actor.id,
    )
    await session.commit()
    mail.request_delivery()
    return invitation, raw_token


async def list_pending_invitations(session: AsyncSession, actor: User) -> list[Invitation]:
    rows = await session.scalars(
        select(Invitation)
        .where(
            Invitation.organization_id == actor.organization_id,
            Invitation.accepted_at.is_(None),
            Invitation.expires_at > datetime.now(UTC),
        )
        .order_by(Invitation.created_at.desc())
    )
    return list(rows)

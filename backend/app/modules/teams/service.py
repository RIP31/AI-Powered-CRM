import uuid

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import ConflictError, NotFoundError
from app.core.permissions import Role
from app.modules.audit import service as audit
from app.modules.teams.models import Team
from app.modules.teams.schemas import TeamCreate, TeamUpdate
from app.modules.users.models import User


async def list_teams(session: AsyncSession, actor: User) -> list[Team]:
    query = select(Team).where(Team.organization_id == actor.organization_id)
    if actor.role is not Role.ADMIN:
        query = query.where(Team.id == actor.team_id)
    return list(await session.scalars(query.order_by(Team.name)))


async def _validate_manager(
    session: AsyncSession, manager_id: uuid.UUID | None, organization_id: uuid.UUID
) -> None:
    if manager_id is None:
        return
    manager = await session.get(User, manager_id)
    if manager is None or manager.organization_id != organization_id:
        raise NotFoundError("Manager not found")
    if manager.role is not Role.MANAGER:
        raise ConflictError("Team manager must have the manager role")


async def create_team(session: AsyncSession, actor: User, data: TeamCreate) -> Team:
    await _validate_manager(session, data.manager_id, actor.organization_id)
    team = Team(organization_id=actor.organization_id, name=data.name, manager_id=data.manager_id)
    session.add(team)
    try:
        await session.flush()
    except IntegrityError as exc:
        await session.rollback()
        raise ConflictError("A team with this name already exists") from exc
    if data.manager_id:
        manager = await session.get(User, data.manager_id)
        if manager is not None:
            manager.team_id = team.id
    audit.record(
        session,
        organization_id=actor.organization_id,
        actor_id=actor.id,
        action="team.created",
        entity_type="team",
        entity_id=team.id,
        after={"name": team.name},
    )
    await session.commit()
    await session.refresh(team)
    return team


async def update_team(
    session: AsyncSession, actor: User, team_id: uuid.UUID, data: TeamUpdate
) -> Team:
    team = await session.get(Team, team_id)
    if team is None or team.organization_id != actor.organization_id:
        raise NotFoundError("Team not found")
    changes = data.model_dump(exclude_unset=True)
    if "manager_id" in changes:
        await _validate_manager(session, changes["manager_id"], actor.organization_id)
    before = {"name": team.name, "manager_id": str(team.manager_id) if team.manager_id else None}
    for field, value in changes.items():
        setattr(team, field, value)
    if changes.get("manager_id"):
        manager = await session.get(User, changes["manager_id"])
        if manager is not None:
            manager.team_id = team.id
    try:
        await session.flush()
    except IntegrityError as exc:
        await session.rollback()
        raise ConflictError("A team with this name already exists") from exc
    audit.record(
        session,
        organization_id=actor.organization_id,
        actor_id=actor.id,
        action="team.updated",
        entity_type="team",
        entity_id=team.id,
        before=before,
        after={"name": team.name, "manager_id": str(team.manager_id) if team.manager_id else None},
    )
    await session.commit()
    await session.refresh(team)
    return team

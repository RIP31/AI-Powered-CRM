import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, status

from app.core.deps import SessionDep, require_permission
from app.core.permissions import Permission
from app.modules.teams import service
from app.modules.teams.schemas import TeamCreate, TeamOut, TeamUpdate
from app.modules.users.models import User

router = APIRouter(prefix="/teams", tags=["teams"])

CanRead = Annotated[User, Depends(require_permission(Permission.TEAMS_READ))]
CanManage = Annotated[User, Depends(require_permission(Permission.TEAMS_MANAGE))]


@router.get("", response_model=list[TeamOut])
async def list_teams(actor: CanRead, session: SessionDep) -> list[TeamOut]:
    return [TeamOut.model_validate(t) for t in await service.list_teams(session, actor)]


@router.post("", response_model=TeamOut, status_code=status.HTTP_201_CREATED)
async def create_team(data: TeamCreate, actor: CanManage, session: SessionDep) -> TeamOut:
    return TeamOut.model_validate(await service.create_team(session, actor, data))


@router.patch("/{team_id}", response_model=TeamOut)
async def update_team(
    team_id: uuid.UUID, data: TeamUpdate, actor: CanManage, session: SessionDep
) -> TeamOut:
    return TeamOut.model_validate(await service.update_team(session, actor, team_id, data))

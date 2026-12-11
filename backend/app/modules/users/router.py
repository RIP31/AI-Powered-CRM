import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query, status

from app.core.deps import CurrentUser, SessionDep, require_permission
from app.core.permissions import Permission
from app.modules.users import service
from app.modules.users.models import User
from app.modules.users.schemas import (
    InvitationCreate,
    InvitationCreated,
    InvitationOut,
    UserOut,
    UserUpdate,
)
from app.shared.schemas import Page, PageParams

router = APIRouter(prefix="/users", tags=["users"])

CanRead = Annotated[User, Depends(require_permission(Permission.USERS_READ))]
CanInvite = Annotated[User, Depends(require_permission(Permission.USERS_INVITE))]


@router.get("", response_model=Page[UserOut])
async def list_users(
    actor: CanRead,
    session: SessionDep,
    page: Annotated[PageParams, Depends()],
    q: Annotated[str | None, Query(max_length=100)] = None,
) -> Page[UserOut]:
    """Admins see everyone; managers see their team; reps see themselves."""
    items, total = await service.list_users(
        session, actor, limit=page.limit, offset=page.offset, q=q
    )
    return Page(
        items=[UserOut.model_validate(u) for u in items],
        total=total,
        limit=page.limit,
        offset=page.offset,
    )


@router.post("/invitations", response_model=InvitationCreated, status_code=status.HTTP_201_CREATED)
async def create_invitation(
    data: InvitationCreate, actor: CanInvite, session: SessionDep
) -> InvitationCreated:
    invitation, token = await service.create_invitation(session, actor, data)
    return InvitationCreated(**InvitationOut.model_validate(invitation).model_dump(), token=token)


@router.get("/invitations", response_model=list[InvitationOut])
async def list_invitations(actor: CanInvite, session: SessionDep) -> list[InvitationOut]:
    rows = await service.list_pending_invitations(session, actor)
    return [InvitationOut.model_validate(i) for i in rows]


@router.get("/{user_id}", response_model=UserOut)
async def get_user(user_id: uuid.UUID, actor: CanRead, session: SessionDep) -> UserOut:
    return UserOut.model_validate(await service.get_user(session, actor, user_id))


@router.patch("/{user_id}", response_model=UserOut)
async def update_user(
    user_id: uuid.UUID, data: UserUpdate, actor: CurrentUser, session: SessionDep
) -> UserOut:
    return UserOut.model_validate(await service.update_user(session, actor, user_id, data))

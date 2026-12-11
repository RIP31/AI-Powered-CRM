import uuid
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, status

from app.core.deps import CurrentUser, SessionDep
from app.modules.tasks import service
from app.modules.tasks.models import TaskStatus
from app.modules.tasks.schemas import TaskCreate, TaskOut, TaskUpdate
from app.shared.enums import Priority
from app.shared.schemas import ListParams, Page

router = APIRouter(prefix="/tasks", tags=["tasks"])


@router.get("", response_model=Page[TaskOut])
async def list_tasks(
    actor: CurrentUser,
    session: SessionDep,
    params: Annotated[ListParams, Depends()],
    status: TaskStatus | None = None,
    assignee_id: uuid.UUID | None = None,
    priority: Priority | None = None,
    due_before: datetime | None = None,
    due_after: datetime | None = None,
    overdue: bool = False,
) -> Page[TaskOut]:
    """For "due today", pass due_after/due_before as the start/end of the user's local day."""
    items, total = await service.list_tasks(
        session,
        actor,
        limit=params.limit,
        offset=params.offset,
        sort=params.sort,
        status=status,
        assignee_id=assignee_id,
        priority=priority,
        due_before=due_before,
        due_after=due_after,
        overdue=overdue,
    )
    return Page(
        items=[TaskOut.model_validate(t) for t in items],
        total=total,
        limit=params.limit,
        offset=params.offset,
    )


@router.post("", response_model=TaskOut, status_code=status.HTTP_201_CREATED)
async def create_task(data: TaskCreate, actor: CurrentUser, session: SessionDep) -> TaskOut:
    return TaskOut.model_validate(await service.create_task(session, actor, data))


@router.get("/{task_id}", response_model=TaskOut)
async def get_task(task_id: uuid.UUID, actor: CurrentUser, session: SessionDep) -> TaskOut:
    return TaskOut.model_validate(await service.get_task(session, actor, task_id))


@router.patch("/{task_id}", response_model=TaskOut)
async def update_task(
    task_id: uuid.UUID, data: TaskUpdate, actor: CurrentUser, session: SessionDep
) -> TaskOut:
    return TaskOut.model_validate(await service.update_task(session, actor, task_id, data))


@router.post("/{task_id}/complete", response_model=TaskOut)
async def complete_task(task_id: uuid.UUID, actor: CurrentUser, session: SessionDep) -> TaskOut:
    return TaskOut.model_validate(await service.complete_task(session, actor, task_id))

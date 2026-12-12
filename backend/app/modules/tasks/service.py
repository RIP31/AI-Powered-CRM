"""Tasks and follow-ups, plus the reminder dispatch that the Celery worker runs."""

import uuid
from datetime import UTC, datetime

from sqlalchemy import Select, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import ConflictError, NotFoundError
from app.core.permissions import owner_scope
from app.modules.audit import service as audit
from app.modules.mail import service as mail
from app.modules.mail import templates
from app.modules.notifications.service import notify
from app.modules.tasks.models import Task, TaskStatus
from app.modules.tasks.schemas import TaskCreate, TaskUpdate
from app.modules.users.models import User
from app.shared.crud import apply_sort, paginate, resolve_owner, snapshot
from app.shared.enums import Priority
from app.shared.links import Links, validate_links

AUDIT_FIELDS = ("title", "assignee_id", "due_at", "reminder_at", "priority", "status")
SORTABLE = {"due_at": Task.due_at, "created_at": Task.created_at, "priority": Task.priority}


def _visible(actor: User) -> Select[Task]:
    """Tasks assigned to someone in the actor's scope, or created by the actor."""
    return select(Task).where(
        Task.organization_id == actor.organization_id,
        owner_scope(actor, Task.assignee_id) | (Task.created_by_id == actor.id),
    )


async def get_task(session: AsyncSession, actor: User, task_id: uuid.UUID) -> Task:
    task = (await session.scalars(_visible(actor).where(Task.id == task_id))).first()
    if task is None:
        raise NotFoundError("Task not found")
    return task


async def list_tasks(
    session: AsyncSession,
    actor: User,
    *,
    limit: int,
    offset: int,
    sort: str | None = None,
    status: TaskStatus | None = None,
    assignee_id: uuid.UUID | None = None,
    priority: Priority | None = None,
    due_before: datetime | None = None,
    due_after: datetime | None = None,
    overdue: bool = False,
) -> tuple[list[Task], int]:
    query = _visible(actor)
    if status:
        query = query.where(Task.status == status)
    if assignee_id:
        query = query.where(Task.assignee_id == assignee_id)
    if priority:
        query = query.where(Task.priority == priority)
    if due_before:
        query = query.where(Task.due_at < due_before)
    if due_after:
        query = query.where(Task.due_at >= due_after)
    if overdue:
        query = query.where(Task.status == TaskStatus.OPEN, Task.due_at < datetime.now(UTC))
    query = apply_sort(query, sort, SORTABLE, Task.due_at.asc().nulls_last())
    return await paginate(session, query, limit, offset)


def _notify_assignee(session: AsyncSession, actor: User, task: Task) -> None:
    if task.assignee_id != actor.id:
        notify(
            session,
            organization_id=task.organization_id,
            user_id=task.assignee_id,
            kind="task_assigned",
            title=f"New task: {task.title}",
            body=f"Assigned by {actor.full_name}",
            task_id=task.id,
        )


async def create_task(session: AsyncSession, actor: User, data: TaskCreate) -> Task:
    await validate_links(
        session, actor, Links(data.lead_id, data.contact_id, data.account_id, data.deal_id)
    )
    assignee_id = await resolve_owner(session, actor, data.assignee_id)
    task = Task(
        organization_id=actor.organization_id,
        created_by_id=actor.id,
        **data.model_dump(exclude={"assignee_id", "reminder_at"}),
        assignee_id=assignee_id,
        reminder_at=data.reminder_at or data.due_at,
    )
    session.add(task)
    await session.flush()
    _notify_assignee(session, actor, task)
    audit.record(
        session,
        organization_id=actor.organization_id,
        actor_id=actor.id,
        action="task.created",
        entity_type="task",
        entity_id=task.id,
        after=snapshot(task, AUDIT_FIELDS),
    )
    await session.commit()
    await session.refresh(task)
    return task


async def update_task(
    session: AsyncSession, actor: User, task_id: uuid.UUID, data: TaskUpdate
) -> Task:
    task = await get_task(session, actor, task_id)
    changes = data.model_dump(exclude_unset=True)
    if changes.get("status") is TaskStatus.COMPLETED:
        raise ConflictError("Use POST /tasks/{id}/complete to complete a task")
    for required in ("title", "priority", "status", "assignee_id"):
        if required in changes and changes[required] is None:
            changes.pop(required)
    reassigned = False
    if "assignee_id" in changes and changes["assignee_id"] != task.assignee_id:
        changes["assignee_id"] = await resolve_owner(session, actor, changes["assignee_id"])
        reassigned = True
    if changes.get("status") is TaskStatus.OPEN and task.status is not TaskStatus.OPEN:
        task.completed_at = None
    # Moving the due date moves a reminder that was following it, and re-arms it.
    if "due_at" in changes and "reminder_at" not in changes and task.reminder_at == task.due_at:
        changes["reminder_at"] = changes["due_at"]
    if "reminder_at" in changes:
        task.reminder_sent_at = None
    before = snapshot(task, AUDIT_FIELDS)
    for field, value in changes.items():
        setattr(task, field, value)
    if reassigned:
        _notify_assignee(session, actor, task)
    audit.record(
        session,
        organization_id=actor.organization_id,
        actor_id=actor.id,
        action="task.updated",
        entity_type="task",
        entity_id=task.id,
        before=before,
        after=snapshot(task, AUDIT_FIELDS),
    )
    await session.commit()
    await session.refresh(task)
    return task


async def complete_task(session: AsyncSession, actor: User, task_id: uuid.UUID) -> Task:
    task = await get_task(session, actor, task_id)
    if task.status is TaskStatus.CANCELLED:
        raise ConflictError("A cancelled task cannot be completed; reopen it first")
    if task.status is TaskStatus.OPEN:
        before = snapshot(task, AUDIT_FIELDS)
        task.status = TaskStatus.COMPLETED
        task.completed_at = datetime.now(UTC)
        audit.record(
            session,
            organization_id=actor.organization_id,
            actor_id=actor.id,
            action="task.completed",
            entity_type="task",
            entity_id=task.id,
            before=before,
            after=snapshot(task, AUDIT_FIELDS),
        )
        await session.commit()
        await session.refresh(task)
    return task


REMINDER_BATCH_SIZE = 500


async def dispatch_due_reminders(session: AsyncSession, now: datetime | None = None) -> int:
    """Notify (and, if they opted in, email) the assignee of every open task whose reminder
    time has passed. Idempotent.

    SKIP LOCKED lets several workers run this at once without sending a reminder twice.
    """
    now = now or datetime.now(UTC)
    tasks = list(
        await session.scalars(
            select(Task)
            .where(
                Task.status == TaskStatus.OPEN,
                Task.reminder_sent_at.is_(None),
                Task.reminder_at <= now,
            )
            .order_by(Task.reminder_at)
            .limit(REMINDER_BATCH_SIZE)
            .with_for_update(skip_locked=True)
        )
    )
    assignee_ids = {task.assignee_id for task in tasks}
    assignees = (
        {u.id: u for u in await session.scalars(select(User).where(User.id.in_(assignee_ids)))}
        if assignee_ids
        else {}
    )
    emailed = False
    for task in tasks:
        assignee = assignees.get(task.assignee_id)
        if assignee is not None and assignee.is_active and assignee.email_task_reminders:
            subject, body = templates.task_reminder(assignee.full_name, task.title, task.due_at)
            mail.queue_email(
                session,
                organization_id=task.organization_id,
                to=assignee.email,
                subject=subject,
                body=body,
                kind="task_reminder",
            )
            emailed = True
        due = f"Due {task.due_at:%Y-%m-%d %H:%M} UTC" if task.due_at else None
        notify(
            session,
            organization_id=task.organization_id,
            user_id=task.assignee_id,
            kind="task_reminder",
            title=f"Reminder: {task.title}",
            body=due,
            task_id=task.id,
        )
        task.reminder_sent_at = now
    await session.commit()
    if emailed:
        mail.request_delivery()
    return len(tasks)

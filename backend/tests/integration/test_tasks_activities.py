from datetime import UTC, datetime, timedelta

from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.tasks.service import dispatch_due_reminders
from tests.conftest import Org, auth_headers

H = auth_headers


def _iso(dt: datetime) -> str:
    return dt.isoformat().replace("+00:00", "Z")


async def _task(client: AsyncClient, user, **body):  # type: ignore[no-untyped-def]
    response = await client.post(
        "/api/v1/tasks", json={"title": "Call back", **body}, headers=H(user)
    )
    assert response.status_code == 201, response.text
    return response.json()


async def _notifications(client: AsyncClient, user) -> dict:  # type: ignore[no-untyped-def, type-arg]
    return (await client.get("/api/v1/notifications", headers=H(user))).json()


async def test_task_defaults_and_completion(client: AsyncClient, acme: Org) -> None:
    due = datetime.now(UTC) + timedelta(days=1)
    task = await _task(client, acme.rep_a, due_at=_iso(due), priority="high")
    assert task["assignee_id"] == str(acme.rep_a.id)
    assert task["reminder_at"] == task["due_at"]

    done = await client.post(f"/api/v1/tasks/{task['id']}/complete", headers=H(acme.rep_a))
    assert done.json()["status"] == "completed" and done.json()["completed_at"]
    reopened = await client.patch(
        f"/api/v1/tasks/{task['id']}", json={"status": "open"}, headers=H(acme.rep_a)
    )
    assert reopened.json()["status"] == "open" and reopened.json()["completed_at"] is None
    direct = await client.patch(
        f"/api/v1/tasks/{task['id']}", json={"status": "completed"}, headers=H(acme.rep_a)
    )
    assert direct.status_code == 409


async def test_assignment_notifies_assignee_and_respects_scope(
    client: AsyncClient, acme: Org
) -> None:
    rep_try = await client.post(
        "/api/v1/tasks",
        json={"title": "x", "assignee_id": str(acme.rep_b.id)},
        headers=H(acme.rep_a),
    )
    assert rep_try.status_code == 403

    task = await _task(client, acme.manager, assignee_id=str(acme.rep_a.id))
    inbox = await _notifications(client, acme.rep_a)
    assert inbox["unread"] == 1
    assert inbox["items"][0]["kind"] == "task_assigned"
    assert inbox["items"][0]["task_id"] == task["id"]
    # rep_b sees neither the task nor rep_a's notification.
    assert (
        await client.get(f"/api/v1/tasks/{task['id']}", headers=H(acme.rep_b))
    ).status_code == 404
    assert (
        await client.post(
            f"/api/v1/notifications/{inbox['items'][0]['id']}/read", headers=H(acme.rep_b)
        )
    ).status_code == 404

    assert (
        await client.post(
            f"/api/v1/notifications/{inbox['items'][0]['id']}/read", headers=H(acme.rep_a)
        )
    ).status_code == 204
    assert (await _notifications(client, acme.rep_a))["unread"] == 0


async def test_overdue_and_due_window_filters(client: AsyncClient, acme: Org) -> None:
    now = datetime.now(UTC)
    await _task(client, acme.rep_a, title="late", due_at=_iso(now - timedelta(hours=2)))
    await _task(client, acme.rep_a, title="today", due_at=_iso(now + timedelta(hours=2)))
    await _task(client, acme.rep_a, title="next week", due_at=_iso(now + timedelta(days=7)))

    overdue = await client.get("/api/v1/tasks", params={"overdue": "true"}, headers=H(acme.rep_a))
    assert [t["title"] for t in overdue.json()["items"]] == ["late"]
    window = await client.get(
        "/api/v1/tasks",
        params={
            "due_after": _iso(now),
            "due_before": _iso(now + timedelta(days=1)),
        },
        headers=H(acme.rep_a),
    )
    assert [t["title"] for t in window.json()["items"]] == ["today"]


async def test_reminders_are_sent_once_and_skip_closed_tasks(
    client: AsyncClient, acme: Org, session: AsyncSession
) -> None:
    now = datetime.now(UTC)
    due_soon = await _task(
        client, acme.rep_a, title="Send proposal", due_at=_iso(now + timedelta(minutes=30))
    )
    done = await _task(
        client, acme.rep_a, title="Done already", due_at=_iso(now + timedelta(minutes=30))
    )
    await client.post(f"/api/v1/tasks/{done['id']}/complete", headers=H(acme.rep_a))
    await _task(client, acme.rep_a, title="Later", due_at=_iso(now + timedelta(days=3)))

    assert await dispatch_due_reminders(session, now) == 0  # nothing due yet
    an_hour_later = now + timedelta(hours=1)
    assert await dispatch_due_reminders(session, an_hour_later) == 1
    assert await dispatch_due_reminders(session, an_hour_later) == 0  # idempotent

    reminders = [
        n
        for n in (await _notifications(client, acme.rep_a))["items"]
        if n["kind"] == "task_reminder"
    ]
    assert [n["title"] for n in reminders] == ["Reminder: Send proposal"]
    assert reminders[0]["task_id"] == due_soon["id"]

    # Moving the due date re-arms the reminder.
    await client.patch(
        f"/api/v1/tasks/{due_soon['id']}",
        json={"due_at": _iso(now + timedelta(hours=2))},
        headers=H(acme.rep_a),
    )
    assert await dispatch_due_reminders(session, an_hour_later) == 0
    assert await dispatch_due_reminders(session, now + timedelta(hours=3)) == 1


async def test_activity_rules(client: AsyncClient, acme: Org) -> None:
    orphan = await client.post(
        "/api/v1/activities", json={"type": "note", "subject": "x"}, headers=H(acme.rep_a)
    )
    assert orphan.status_code == 422

    theirs = (
        await client.post(
            "/api/v1/contacts", json={"first_name": "A", "last_name": "B"}, headers=H(acme.rep_b)
        )
    ).json()
    hidden = await client.post(
        "/api/v1/activities",
        json={"type": "note", "subject": "x", "contact_id": theirs["id"]},
        headers=H(acme.rep_a),
    )
    assert hidden.status_code == 404

    mine = (
        await client.post(
            "/api/v1/contacts", json={"first_name": "C", "last_name": "D"}, headers=H(acme.rep_a)
        )
    ).json()
    by_manager = (
        await client.post(
            "/api/v1/activities",
            json={
                "type": "meeting",
                "subject": "QBR",
                "contact_id": mine["id"],
                "duration_minutes": 45,
            },
            headers=H(acme.manager),
        )
    ).json()
    # A rep can't edit an activity someone else logged, even on their own contact.
    edit = await client.patch(
        f"/api/v1/activities/{by_manager['id']}", json={"subject": "y"}, headers=H(acme.rep_a)
    )
    assert edit.status_code in (403, 404)


def test_celery_schedule_runs_reminder_job() -> None:
    from app.workers.celery_app import celery_app
    from app.workers.jobs import send_due_reminders

    entry = celery_app.conf.beat_schedule["send-due-task-reminders"]
    assert entry["task"] == send_due_reminders.name
    assert send_due_reminders.name in celery_app.tasks


def test_worker_process_can_load_every_model() -> None:
    """The worker imports only the jobs module; all mappers must still configure there.

    Regression: the worker once failed with NoReferencedTableError because the organizations
    model was never imported in the worker process.
    """
    import subprocess
    import sys

    code = (
        "import app.workers.jobs\n"
        "from app.shared.models import Base\n"
        "for table in Base.metadata.tables.values():\n"
        "    for fk in table.foreign_keys:\n"
        "        fk.column  # raises NoReferencedTableError if the target was never imported\n"
    )
    result = subprocess.run(  # noqa: S603 - fixed code, current interpreter
        [sys.executable, "-c", code], capture_output=True, text=True, check=False
    )
    assert result.returncode == 0, result.stderr

"""Celery application: background jobs and the periodic schedule (beat)."""

from celery import Celery

import app.models  # noqa: F401  - register every table so cross-module foreign keys resolve
from app.core.config import get_settings
from app.core.logging import configure_logging

settings = get_settings()
configure_logging(settings.log_level)

celery_app = Celery("crm", broker=settings.redis_url, backend=None, include=["app.workers.jobs"])
celery_app.conf.update(
    task_acks_late=True,  # a job interrupted by a crash is redelivered, not lost
    worker_prefetch_multiplier=1,
    task_time_limit=300,
    timezone="UTC",
    beat_schedule={
        "send-due-task-reminders": {
            "task": "app.workers.jobs.send_due_reminders",
            "schedule": settings.reminder_interval_seconds,
        },
        "deliver-queued-emails": {
            "task": "app.workers.jobs.deliver_emails",
            "schedule": settings.email_poll_interval_seconds,
        },
    },
)

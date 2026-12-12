"""Celery jobs. Each job opens its own short-lived async engine and runs one service call."""

import asyncio
import logging

from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from app.core.config import get_settings
from app.modules.mail.service import deliver_pending
from app.modules.tasks.service import dispatch_due_reminders
from app.workers.celery_app import celery_app

logger = logging.getLogger(__name__)


async def _send_due_reminders() -> int:
    engine = create_async_engine(get_settings().database_url, poolclass=NullPool)
    try:
        async with async_sessionmaker(engine, expire_on_commit=False)() as session:
            return await dispatch_due_reminders(session)
    finally:
        await engine.dispose()


@celery_app.task(name="app.workers.jobs.send_due_reminders")  # type: ignore[untyped-decorator]
def send_due_reminders() -> int:
    sent = asyncio.run(_send_due_reminders())
    logger.info("task reminders dispatched", extra={"extra_fields": {"count": sent}})
    return sent


async def _deliver_emails() -> int:
    engine = create_async_engine(get_settings().database_url, poolclass=NullPool)
    try:
        async with async_sessionmaker(engine, expire_on_commit=False)() as session:
            return await deliver_pending(session)
    finally:
        await engine.dispose()


@celery_app.task(name="app.workers.jobs.deliver_emails")  # type: ignore[untyped-decorator]
def deliver_emails() -> int:
    """Send queued emails. Runs on a schedule and whenever the API queues a new email."""
    sent = asyncio.run(_deliver_emails())
    if sent:
        logger.info("emails delivered", extra={"extra_fields": {"count": sent}})
    return sent

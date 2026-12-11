import enum
import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, String, Text, text
from sqlalchemy.orm import Mapped, mapped_column

from app.shared.enums import Priority, pg_enum
from app.shared.models import Base, OrganizationScopedMixin, TimestampMixin, UUIDPrimaryKeyMixin


class TaskStatus(enum.StrEnum):
    OPEN = "open"
    COMPLETED = "completed"
    CANCELLED = "cancelled"


class Task(UUIDPrimaryKeyMixin, TimestampMixin, OrganizationScopedMixin, Base):
    """A follow-up someone has to do, optionally about a lead, contact, account or deal."""

    __tablename__ = "tasks"
    __table_args__ = (
        CheckConstraint(
            "(status = 'completed') = (completed_at IS NOT NULL)", name="completed_consistent"
        ),
        Index("ix_tasks_assignee_status_due", "assignee_id", "status", "due_at"),
        # The reminder job's work queue: small, and exactly what it scans.
        Index(
            "ix_tasks_reminder_queue",
            "reminder_at",
            postgresql_where=text("status = 'open' AND reminder_sent_at IS NULL"),
        ),
    )

    title: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, default=None)
    assignee_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    created_by_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), index=True, default=None
    )
    due_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=None)
    priority: Mapped[Priority] = mapped_column(
        pg_enum(Priority, "priority"), default=Priority.MEDIUM, nullable=False
    )
    status: Mapped[TaskStatus] = mapped_column(
        pg_enum(TaskStatus, "task_status"), default=TaskStatus.OPEN, nullable=False
    )
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=None)
    reminder_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=None)
    reminder_sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=None)

    lead_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("leads.id", ondelete="SET NULL"), index=True, default=None
    )
    contact_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("contacts.id", ondelete="SET NULL"), index=True, default=None
    )
    account_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("accounts.id", ondelete="SET NULL"), index=True, default=None
    )
    deal_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("deals.id", ondelete="SET NULL"), index=True, default=None
    )

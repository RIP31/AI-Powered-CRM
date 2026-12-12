import enum
import uuid
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Index, SmallInteger, String, Text, text
from sqlalchemy.orm import Mapped, mapped_column

from app.shared.enums import pg_enum
from app.shared.models import Base, OrganizationScopedMixin, TimestampMixin, UUIDPrimaryKeyMixin


class EmailStatus(enum.StrEnum):
    QUEUED = "queued"
    SENT = "sent"
    FAILED = "failed"


class EmailMessage(UUIDPrimaryKeyMixin, TimestampMixin, OrganizationScopedMixin, Base):
    """One outgoing email: an outbox row the worker delivers, then a record of what happened.

    Emails are written in the same transaction as the change that causes them, so an email is
    never sent for a change that rolled back, and never lost for one that committed.
    Bodies of sensitive emails (password reset links) are wiped once delivery has finished.
    """

    __tablename__ = "email_messages"
    __table_args__ = (
        # The delivery job's work queue: only rows still waiting to be sent.
        Index(
            "ix_email_messages_delivery_queue",
            "next_attempt_at",
            postgresql_where=text("status = 'queued'"),
        ),
        Index("ix_email_messages_org_created", "organization_id", "created_at"),
    )

    kind: Mapped[str] = mapped_column(String(50), nullable=False)
    to_address: Mapped[str] = mapped_column(String(320), nullable=False)
    reply_to: Mapped[str | None] = mapped_column(String(320), default=None)
    subject: Mapped[str] = mapped_column(String(300), nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    sensitive: Mapped[bool] = mapped_column(default=False, server_default="false")
    status: Mapped[EmailStatus] = mapped_column(
        pg_enum(EmailStatus, "email_status"), default=EmailStatus.QUEUED, nullable=False
    )
    attempts: Mapped[int] = mapped_column(SmallInteger, default=0, server_default="0")
    next_attempt_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    last_error: Mapped[str | None] = mapped_column(String(500), default=None)
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=None)
    created_by_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), default=None
    )

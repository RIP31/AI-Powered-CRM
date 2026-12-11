import enum
import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.shared.enums import pg_enum
from app.shared.models import (
    Base,
    OrganizationScopedMixin,
    OwnedMixin,
    SoftDeleteMixin,
    TimestampMixin,
    UUIDPrimaryKeyMixin,
)


class ActivityType(enum.StrEnum):
    CALL = "call"
    EMAIL = "email"
    MEETING = "meeting"
    NOTE = "note"


class Activity(
    UUIDPrimaryKeyMixin, TimestampMixin, SoftDeleteMixin, OrganizationScopedMixin, OwnedMixin, Base
):
    """Something that happened with a customer: a call, email, meeting or note.

    Real foreign keys to each parent type (not entity_type/entity_id), with a CHECK that at
    least one is set, so the database guarantees every activity is attached to something.
    owner_id is the user who logged it.
    """

    __tablename__ = "activities"
    __table_args__ = (
        CheckConstraint(
            "num_nonnulls(lead_id, contact_id, account_id, deal_id) >= 1", name="has_parent"
        ),
        CheckConstraint("duration_minutes IS NULL OR duration_minutes >= 0", name="duration"),
        Index("ix_activities_org_occurred", "organization_id", "occurred_at"),
    )

    type: Mapped[ActivityType] = mapped_column(
        pg_enum(ActivityType, "activity_type"), nullable=False
    )
    subject: Mapped[str] = mapped_column(String(200), nullable=False)
    body: Mapped[str | None] = mapped_column(Text, default=None)
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    duration_minutes: Mapped[int | None] = mapped_column(Integer, default=None)

    lead_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("leads.id", ondelete="CASCADE"), index=True, default=None
    )
    contact_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("contacts.id", ondelete="CASCADE"), index=True, default=None
    )
    account_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("accounts.id", ondelete="CASCADE"), index=True, default=None
    )
    deal_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("deals.id", ondelete="CASCADE"), index=True, default=None
    )

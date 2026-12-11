import enum
import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Numeric,
    SmallInteger,
    String,
    Text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.shared.enums import Priority, pg_enum
from app.shared.models import (
    Base,
    OrganizationScopedMixin,
    OwnedMixin,
    SoftDeleteMixin,
    TimestampMixin,
    UUIDPrimaryKeyMixin,
)


class LeadSource(enum.StrEnum):
    WEBSITE = "website"
    REFERRAL = "referral"
    EVENT = "event"
    COLD_CALL = "cold_call"
    EMAIL_CAMPAIGN = "email_campaign"
    SOCIAL = "social"
    PARTNER = "partner"
    OTHER = "other"


class LeadStatus(enum.StrEnum):
    NEW = "new"
    CONTACTED = "contacted"
    QUALIFIED = "qualified"
    UNQUALIFIED = "unqualified"
    CONVERTED = "converted"


class Lead(
    UUIDPrimaryKeyMixin, TimestampMixin, SoftDeleteMixin, OrganizationScopedMixin, OwnedMixin, Base
):
    """An unqualified prospect. Conversion turns it into a contact, an account and a deal."""

    __tablename__ = "leads"
    __table_args__ = (
        CheckConstraint(
            "(status = 'converted') = (converted_at IS NOT NULL)", name="converted_consistent"
        ),
        CheckConstraint("estimated_value IS NULL OR estimated_value >= 0", name="estimated_value"),
        Index("ix_leads_org_owner", "organization_id", "owner_id"),
        Index("ix_leads_org_status", "organization_id", "status"),
        Index("ix_leads_org_score", "organization_id", "score"),
        CheckConstraint("score IS NULL OR score BETWEEN 0 AND 100", name="score_range"),
    )

    first_name: Mapped[str] = mapped_column(String(100), nullable=False)
    last_name: Mapped[str] = mapped_column(String(100), nullable=False)
    email: Mapped[str | None] = mapped_column(String(320), default=None)
    phone: Mapped[str | None] = mapped_column(String(50), default=None)
    company_name: Mapped[str | None] = mapped_column(String(200), default=None)
    job_title: Mapped[str | None] = mapped_column(String(150), default=None)
    source: Mapped[LeadSource] = mapped_column(
        pg_enum(LeadSource, "lead_source"), default=LeadSource.OTHER, nullable=False
    )
    status: Mapped[LeadStatus] = mapped_column(
        pg_enum(LeadStatus, "lead_status"), default=LeadStatus.NEW, nullable=False
    )
    priority: Mapped[Priority] = mapped_column(
        pg_enum(Priority, "priority"), default=Priority.MEDIUM, nullable=False
    )
    estimated_value: Mapped[Decimal | None] = mapped_column(Numeric(14, 2), default=None)
    notes: Mapped[str | None] = mapped_column(Text, default=None)

    converted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=None)
    converted_contact_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("contacts.id", ondelete="SET NULL"), default=None
    )
    converted_account_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("accounts.id", ondelete="SET NULL"), default=None
    )
    converted_deal_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("deals.id", ondelete="SET NULL"), default=None
    )

    # Lead scoring (demo model). Written by app.modules.scoring; never set by API clients.
    score: Mapped[int | None] = mapped_column(SmallInteger, default=None)
    score_factors: Mapped[list[dict[str, Any]] | None] = mapped_column(JSONB, default=None)
    scored_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=None)
    score_model_version: Mapped[str | None] = mapped_column(String(80), default=None)

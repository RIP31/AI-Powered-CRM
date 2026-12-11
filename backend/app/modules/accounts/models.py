from decimal import Decimal

from sqlalchemy import CheckConstraint, Index, Integer, Numeric, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.shared.models import (
    Base,
    OrganizationScopedMixin,
    OwnedMixin,
    SoftDeleteMixin,
    TimestampMixin,
    UUIDPrimaryKeyMixin,
)


class Account(
    UUIDPrimaryKeyMixin, TimestampMixin, SoftDeleteMixin, OrganizationScopedMixin, OwnedMixin, Base
):
    """A company we sell to. Contacts work at accounts; deals are opened against accounts."""

    __tablename__ = "accounts"
    __table_args__ = (
        CheckConstraint("employee_count IS NULL OR employee_count >= 0", name="employee_count"),
        CheckConstraint("annual_revenue IS NULL OR annual_revenue >= 0", name="annual_revenue"),
        Index("ix_accounts_org_owner", "organization_id", "owner_id"),
        Index(
            "ix_accounts_name_trgm",
            "name",
            postgresql_using="gin",
            postgresql_ops={"name": "gin_trgm_ops"},
        ),
    )

    name: Mapped[str] = mapped_column(String(200), nullable=False)
    industry: Mapped[str | None] = mapped_column(String(100), default=None)
    website: Mapped[str | None] = mapped_column(String(300), default=None)
    phone: Mapped[str | None] = mapped_column(String(50), default=None)
    employee_count: Mapped[int | None] = mapped_column(Integer, default=None)
    annual_revenue: Mapped[Decimal | None] = mapped_column(Numeric(16, 2), default=None)
    city: Mapped[str | None] = mapped_column(String(100), default=None)
    country: Mapped[str | None] = mapped_column(String(100), default=None)
    notes: Mapped[str | None] = mapped_column(Text, default=None)

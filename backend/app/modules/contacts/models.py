import uuid

from sqlalchemy import ForeignKey, Index, String, text
from sqlalchemy.orm import Mapped, mapped_column

from app.shared.models import (
    Base,
    OrganizationScopedMixin,
    OwnedMixin,
    SoftDeleteMixin,
    TimestampMixin,
    UUIDPrimaryKeyMixin,
)


class Contact(
    UUIDPrimaryKeyMixin, TimestampMixin, SoftDeleteMixin, OrganizationScopedMixin, OwnedMixin, Base
):
    """A person. Usually works at an account, but an account is optional."""

    __tablename__ = "contacts"
    __table_args__ = (
        # One live contact per email per organization, case-insensitive.
        Index(
            "uq_contacts_org_email",
            "organization_id",
            text("lower(email)"),
            unique=True,
            postgresql_where=text("deleted_at IS NULL AND email IS NOT NULL"),
        ),
        Index("ix_contacts_org_owner", "organization_id", "owner_id"),
    )

    account_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("accounts.id", ondelete="SET NULL"), index=True, default=None
    )
    first_name: Mapped[str] = mapped_column(String(100), nullable=False)
    last_name: Mapped[str] = mapped_column(String(100), nullable=False)
    email: Mapped[str | None] = mapped_column(String(320), default=None)
    phone: Mapped[str | None] = mapped_column(String(50), default=None)
    job_title: Mapped[str | None] = mapped_column(String(150), default=None)

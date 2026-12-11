import uuid
from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, Field

from app.shared.schemas import ORMModel


class AccountBase(BaseModel):
    industry: str | None = Field(default=None, max_length=100)
    website: str | None = Field(default=None, max_length=300)
    phone: str | None = Field(default=None, max_length=50)
    employee_count: int | None = Field(default=None, ge=0)
    annual_revenue: Decimal | None = Field(default=None, ge=0, max_digits=16, decimal_places=2)
    city: str | None = Field(default=None, max_length=100)
    country: str | None = Field(default=None, max_length=100)
    notes: str | None = Field(default=None, max_length=10_000)


class AccountCreate(AccountBase):
    name: str = Field(min_length=1, max_length=200)
    owner_id: uuid.UUID | None = None


class AccountUpdate(AccountBase):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    owner_id: uuid.UUID | None = None


class AccountOut(ORMModel):
    id: uuid.UUID
    name: str
    industry: str | None
    website: str | None
    phone: str | None
    employee_count: int | None
    annual_revenue: Decimal | None
    city: str | None
    country: str | None
    notes: str | None
    owner_id: uuid.UUID
    created_at: datetime
    updated_at: datetime

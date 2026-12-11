import uuid
from datetime import datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, EmailStr, Field, field_validator, model_validator

from app.modules.leads.models import LeadSource, LeadStatus
from app.modules.scoring.bands import band_for
from app.shared.enums import Priority
from app.shared.schemas import ORMModel

Money = Field(default=None, ge=0, max_digits=14, decimal_places=2)


class LeadBase(BaseModel):
    email: EmailStr | None = None
    phone: str | None = Field(default=None, max_length=50)
    company_name: str | None = Field(default=None, max_length=200)
    job_title: str | None = Field(default=None, max_length=150)
    estimated_value: Decimal | None = Money
    notes: str | None = Field(default=None, max_length=10_000)

    @field_validator("email")
    @classmethod
    def _lower(cls, v: str | None) -> str | None:
        return v.lower() if v else v


class LeadCreate(LeadBase):
    first_name: str = Field(min_length=1, max_length=100)
    last_name: str = Field(min_length=1, max_length=100)
    source: LeadSource = LeadSource.OTHER
    status: LeadStatus = LeadStatus.NEW
    priority: Priority = Priority.MEDIUM
    owner_id: uuid.UUID | None = None

    @field_validator("status")
    @classmethod
    def _not_converted(cls, v: LeadStatus) -> LeadStatus:
        if v is LeadStatus.CONVERTED:
            raise ValueError("Use POST /leads/{id}/convert to convert a lead")
        return v


class LeadUpdate(LeadBase):
    first_name: str | None = Field(default=None, min_length=1, max_length=100)
    last_name: str | None = Field(default=None, min_length=1, max_length=100)
    source: LeadSource | None = None
    status: LeadStatus | None = None
    priority: Priority | None = None

    @field_validator("status")
    @classmethod
    def _not_converted(cls, v: LeadStatus | None) -> LeadStatus | None:
        if v is LeadStatus.CONVERTED:
            raise ValueError("Use POST /leads/{id}/convert to convert a lead")
        return v


class LeadAssign(BaseModel):
    owner_id: uuid.UUID


class LeadConvert(BaseModel):
    """Options for converting a lead. Everything happens in one transaction."""

    account_id: uuid.UUID | None = Field(
        default=None, description="Attach to an existing account instead of creating one"
    )
    create_account: bool = Field(
        default=True, description="Create an account from company_name when account_id is unset"
    )
    create_deal: bool = True
    deal_name: str | None = Field(default=None, max_length=200)
    deal_amount: Decimal | None = Money
    pipeline_id: uuid.UUID | None = Field(default=None, description="Defaults to the org default")
    expected_close_date: datetime | None = None

    @model_validator(mode="after")
    def _account_choice(self) -> "LeadConvert":
        if self.account_id is not None:
            self.create_account = False
        return self


class ScoreFactor(BaseModel):
    key: str
    label: str
    detail: str
    impact: int = Field(description="Points this factor adds to (or takes from) the score")


class LeadOut(ORMModel):
    id: uuid.UUID
    first_name: str
    last_name: str
    email: str | None
    phone: str | None
    company_name: str | None
    job_title: str | None
    source: LeadSource
    status: LeadStatus
    priority: Priority
    estimated_value: Decimal | None
    notes: str | None
    owner_id: uuid.UUID
    converted_at: datetime | None
    converted_contact_id: uuid.UUID | None
    converted_account_id: uuid.UUID | None
    converted_deal_id: uuid.UUID | None
    score: int | None = Field(description="Demo model: estimated chance of converting, 0-100")
    score_band: Literal["hot", "warm", "cold"] | None = None
    score_factors: list[ScoreFactor] | None
    scored_at: datetime | None
    score_model_version: str | None
    created_at: datetime
    updated_at: datetime

    @model_validator(mode="after")
    def _band(self) -> "LeadOut":
        self.score_band = band_for(self.score)  # type: ignore[assignment]
        return self


class LeadConversionOut(BaseModel):
    lead: LeadOut
    contact_id: uuid.UUID
    account_id: uuid.UUID | None
    deal_id: uuid.UUID | None

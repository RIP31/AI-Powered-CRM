import uuid
from datetime import date, datetime
from decimal import Decimal

from pydantic import BaseModel, Field, field_validator, model_validator

from app.modules.deals.models import DealStatus
from app.shared.schemas import ORMModel


class StageIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    win_probability: Decimal = Field(ge=0, le=1, max_digits=3, decimal_places=2)
    is_won: bool = False
    is_lost: bool = False

    @model_validator(mode="after")
    def _closed_stage_probability(self) -> "StageIn":
        if self.is_won and self.is_lost:
            raise ValueError("A stage cannot be both won and lost")
        if self.is_won and self.win_probability != 1:
            raise ValueError("A won stage must have win_probability 1")
        if self.is_lost and self.win_probability != 0:
            raise ValueError("A lost stage must have win_probability 0")
        return self


class PipelineCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    is_default: bool = False
    stages: list[StageIn] = Field(min_length=2, max_length=20)

    @model_validator(mode="after")
    def _stages(self) -> "PipelineCreate":
        names = [s.name.lower() for s in self.stages]
        if len(set(names)) != len(names):
            raise ValueError("Stage names must be unique")
        if not any(s.is_won for s in self.stages) or not any(s.is_lost for s in self.stages):
            raise ValueError("A pipeline needs at least one won and one lost stage")
        return self


class StageOut(ORMModel):
    id: uuid.UUID
    name: str
    position: int
    win_probability: Decimal
    is_won: bool
    is_lost: bool


class PipelineOut(ORMModel):
    id: uuid.UUID
    name: str
    is_default: bool
    stages: list[StageOut]


class DealBase(BaseModel):
    account_id: uuid.UUID | None = None
    contact_id: uuid.UUID | None = None
    amount: Decimal | None = Field(default=None, ge=0, max_digits=14, decimal_places=2)
    currency: str | None = Field(default=None, min_length=3, max_length=3)
    expected_close_date: date | None = None

    @field_validator("currency")
    @classmethod
    def _upper(cls, v: str | None) -> str | None:
        return v.upper() if v else v


class DealCreate(DealBase):
    name: str = Field(min_length=1, max_length=200)
    pipeline_id: uuid.UUID | None = Field(default=None, description="Defaults to the org default")
    stage_id: uuid.UUID | None = Field(default=None, description="Defaults to the first stage")
    owner_id: uuid.UUID | None = None


class DealUpdate(DealBase):
    """Stage changes go through POST /deals/{id}/move-stage so history is always recorded."""

    name: str | None = Field(default=None, min_length=1, max_length=200)
    owner_id: uuid.UUID | None = None


class MoveStage(BaseModel):
    stage_id: uuid.UUID
    lost_reason: str | None = Field(default=None, max_length=2000)


class DealOut(ORMModel):
    id: uuid.UUID
    name: str
    account_id: uuid.UUID | None
    contact_id: uuid.UUID | None
    pipeline_id: uuid.UUID
    stage_id: uuid.UUID
    amount: Decimal
    currency: str
    expected_close_date: date | None
    status: DealStatus
    closed_at: datetime | None
    lost_reason: str | None
    owner_id: uuid.UUID
    created_at: datetime
    updated_at: datetime


class StageHistoryOut(ORMModel):
    id: uuid.UUID
    from_stage_id: uuid.UUID | None
    to_stage_id: uuid.UUID
    amount: Decimal
    changed_by_id: uuid.UUID | None
    changed_at: datetime


class BoardColumn(BaseModel):
    stage: StageOut
    deals: list[DealOut]
    deal_count: int
    total_amount: Decimal
    weighted_amount: Decimal


class PipelineBoard(BaseModel):
    pipeline: PipelineOut
    columns: list[BoardColumn]

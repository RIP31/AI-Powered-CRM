import uuid
from datetime import datetime

from pydantic import BaseModel, EmailStr, Field, field_validator

from app.shared.schemas import ORMModel


def _lower(v: str | None) -> str | None:
    return v.lower() if v else v


class ContactBase(BaseModel):
    account_id: uuid.UUID | None = None
    email: EmailStr | None = None
    phone: str | None = Field(default=None, max_length=50)
    job_title: str | None = Field(default=None, max_length=150)

    _normalise_email = field_validator("email")(_lower)


class ContactCreate(ContactBase):
    first_name: str = Field(min_length=1, max_length=100)
    last_name: str = Field(min_length=1, max_length=100)
    owner_id: uuid.UUID | None = None


class ContactUpdate(ContactBase):
    first_name: str | None = Field(default=None, min_length=1, max_length=100)
    last_name: str | None = Field(default=None, min_length=1, max_length=100)
    owner_id: uuid.UUID | None = None


class ContactOut(ORMModel):
    id: uuid.UUID
    account_id: uuid.UUID | None
    first_name: str
    last_name: str
    email: str | None
    phone: str | None
    job_title: str | None
    owner_id: uuid.UUID
    created_at: datetime
    updated_at: datetime

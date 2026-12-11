"""Shared request/response schemas."""

from typing import TypeVar

from fastapi import Query
from pydantic import BaseModel, ConfigDict

T = TypeVar("T")


class ORMModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class PageParams:
    """Offset pagination with a hard cap so clients cannot request unbounded lists."""

    def __init__(
        self,
        limit: int = Query(25, ge=1, le=100),
        offset: int = Query(0, ge=0),
    ) -> None:
        self.limit = limit
        self.offset = offset


class Page[T](BaseModel):
    items: list[T]
    total: int
    limit: int
    offset: int


class ListParams(PageParams):
    """Paging plus free-text search and sorting, shared by the CRM record lists."""

    def __init__(
        self,
        limit: int = Query(25, ge=1, le=100),
        offset: int = Query(0, ge=0),
        q: str | None = Query(None, max_length=100, description="Case-insensitive search"),
        sort: str | None = Query(None, max_length=40, description="e.g. name or -created_at"),
    ) -> None:
        super().__init__(limit, offset)
        self.q = q
        self.sort = sort

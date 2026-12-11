import enum

from sqlalchemy import Enum


class Priority(enum.StrEnum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


def pg_enum(enum_cls: type[enum.Enum], name: str) -> Enum:
    """A native Postgres enum that stores the members' values (not their names)."""
    return Enum(enum_cls, name=name, values_callable=lambda e: [m.value for m in e])

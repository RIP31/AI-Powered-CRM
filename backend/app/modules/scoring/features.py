"""Turn a lead into the model's feature vector.

Shared by offline training (synthetic leads) and online scoring (database leads), so the two can
never drift apart. Works on any object with the Lead attribute names.
"""

import math
import re
from dataclasses import dataclass
from decimal import Decimal
from typing import Protocol

from app.modules.leads.models import LeadSource
from app.shared.enums import Priority

FREE_DOMAINS = frozenset(
    {"gmail.com", "yahoo.com", "outlook.com", "hotmail.com", "icloud.com", "proton.me", "aol.com"}
)
SOURCES = tuple(LeadSource)
PRIORITY_LEVEL = {Priority.LOW: 0, Priority.MEDIUM: 1, Priority.HIGH: 2}
MAX_ACTIVITIES = 10  # the effect saturates; capping stops the model extrapolating

_SENIORITY_PATTERNS = (
    (4, re.compile(r"\b(ceo|cto|cfo|coo|cio|cmo|chief|founder|co-founder|owner|president)\b")),
    (3, re.compile(r"\b(vp|vice president|director|head)\b")),
    (2, re.compile(r"\b(manager|lead|principal|supervisor)\b")),
)


class LeadLike(Protocol):
    @property
    def email(self) -> str | None: ...
    @property
    def phone(self) -> str | None: ...
    @property
    def company_name(self) -> str | None: ...
    @property
    def job_title(self) -> str | None: ...
    @property
    def source(self) -> LeadSource: ...
    @property
    def priority(self) -> Priority: ...
    @property
    def estimated_value(self) -> Decimal | None: ...


def seniority(title: str | None) -> int:
    """0 unknown, 1 individual contributor, 2 manager, 3 director/VP, 4 C-level/founder."""
    if not title or not title.strip():
        return 0
    lowered = title.lower()
    for level, pattern in _SENIORITY_PATTERNS:
        if pattern.search(lowered):
            return level
    return 1


def is_free_email(email: str | None) -> bool:
    return bool(email) and email.rsplit("@", 1)[-1].lower() in FREE_DOMAINS  # type: ignore[union-attr]


@dataclass(frozen=True)
class FeatureGroup:
    """Columns that are explained together, e.g. the one-hot source columns."""

    key: str
    label: str
    columns: tuple[str, ...]


FEATURE_NAMES: tuple[str, ...] = (
    *(f"source_{s.value}" for s in SOURCES),
    "priority",
    "seniority",
    "has_email",
    "free_email",
    "has_phone",
    "has_company",
    "log_value",
    "value_missing",
    "activity_count",
)

GROUPS: tuple[FeatureGroup, ...] = (
    FeatureGroup("source", "Lead source", tuple(f"source_{s.value}" for s in SOURCES)),
    FeatureGroup("priority", "Priority", ("priority",)),
    FeatureGroup("seniority", "Job seniority", ("seniority",)),
    FeatureGroup("email", "Email", ("has_email", "free_email")),
    FeatureGroup("phone", "Phone number", ("has_phone",)),
    FeatureGroup("company", "Company name", ("has_company",)),
    FeatureGroup("value", "Estimated value", ("log_value", "value_missing")),
    FeatureGroup("activity", "Logged activities", ("activity_count",)),
)


def extract(lead: LeadLike, activity_count: int) -> list[float]:
    value = float(lead.estimated_value) if lead.estimated_value is not None else None
    row: dict[str, float] = {f"source_{s.value}": float(lead.source == s) for s in SOURCES}
    row.update(
        priority=float(PRIORITY_LEVEL[lead.priority]),
        seniority=float(seniority(lead.job_title)),
        has_email=float(bool(lead.email)),
        free_email=float(is_free_email(lead.email)),
        has_phone=float(bool(lead.phone)),
        has_company=float(bool(lead.company_name)),
        log_value=math.log10(value + 1) if value is not None else 0.0,
        value_missing=float(value is None),
        activity_count=float(min(activity_count, MAX_ACTIVITIES)),
    )
    return [row[name] for name in FEATURE_NAMES]

"""Parse and validate a leads CSV. Pure functions: no database access here."""

import csv
import io
from dataclasses import dataclass, field
from typing import Any

from pydantic import ValidationError

from app.core.exceptions import AppError
from app.modules.leads.schemas import LeadCreate

MAX_ROWS = 5_000
COLUMNS = (
    "first_name",
    "last_name",
    "email",
    "phone",
    "company_name",
    "job_title",
    "source",
    "status",
    "priority",
    "estimated_value",
    "notes",
    "owner_email",
)
REQUIRED = ("first_name", "last_name")
# Headers people commonly use in exports from other tools.
ALIASES = {
    "first": "first_name",
    "firstname": "first_name",
    "given_name": "first_name",
    "last": "last_name",
    "lastname": "last_name",
    "surname": "last_name",
    "family_name": "last_name",
    "email_address": "email",
    "e_mail": "email",
    "phone_number": "phone",
    "mobile": "phone",
    "company": "company_name",
    "organization": "company_name",
    "organisation": "company_name",
    "title": "job_title",
    "lead_source": "source",
    "value": "estimated_value",
    "deal_value": "estimated_value",
    "owner": "owner_email",
}


def normalize_header(header: str) -> str:
    key = header.strip().lower().replace("-", "_").replace(" ", "_")
    return ALIASES.get(key, key)


@dataclass
class RowError:
    row: int  # 1-based line in the file, counting the header as line 1
    field: str | None
    message: str


@dataclass
class ParsedRow:
    row: int
    data: LeadCreate
    owner_email: str | None


@dataclass
class ParseResult:
    rows: list[ParsedRow] = field(default_factory=list)
    errors: list[RowError] = field(default_factory=list)
    total_rows: int = 0
    ignored_columns: list[str] = field(default_factory=list)


def _clean(value: str | None) -> str | None:
    if value is None:
        return None
    value = value.strip()
    return value or None


def decode(raw: bytes) -> str:
    for encoding in ("utf-8-sig", "cp1252"):
        try:
            return raw.decode(encoding)
        except UnicodeDecodeError:
            continue
    raise AppError("Could not read the file. Save it as CSV (UTF-8) and try again.")


def parse(text: str) -> ParseResult:
    reader = csv.reader(io.StringIO(text))
    try:
        header = next(reader)
    except StopIteration:
        raise AppError("The file is empty") from None
    columns = [normalize_header(h) for h in header]
    missing = [c for c in REQUIRED if c not in columns]
    if missing:
        raise AppError(f"Missing required column(s): {', '.join(missing)}")
    result = ParseResult(
        ignored_columns=[
            h for h, c in zip(header, columns, strict=True) if c not in COLUMNS and h.strip()
        ]
    )

    for line_no, values in enumerate(reader, start=2):
        if not any(v.strip() for v in values):
            continue  # blank line
        result.total_rows += 1
        if result.total_rows > MAX_ROWS:
            raise AppError(f"Too many rows: the limit is {MAX_ROWS:,} per file")
        record: dict[str, Any] = {}
        for column, value in zip(columns, values, strict=False):
            if column in COLUMNS:
                record[column] = _clean(value)
        owner_email = record.pop("owner_email", None)
        for enum_field in ("source", "status", "priority"):
            if record.get(enum_field):
                record[enum_field] = record[enum_field].lower().replace(" ", "_")
        if record.get("estimated_value"):
            record["estimated_value"] = record["estimated_value"].replace(",", "").lstrip("$")
        payload = {k: v for k, v in record.items() if v is not None}
        try:
            data = LeadCreate.model_validate(payload)
        except ValidationError as exc:
            for err in exc.errors():
                loc = ".".join(str(p) for p in err["loc"]) or None
                result.errors.append(RowError(line_no, loc, err["msg"]))
            continue
        result.rows.append(ParsedRow(line_no, data, owner_email.lower() if owner_email else None))
    return result


def template() -> str:
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(COLUMNS)
    writer.writerow(
        [
            "Priya",
            "Shah",
            "priya@northwind.example.com",
            "+1-555-0100",
            "Northwind Labs",
            "VP Sales",
            "referral",
            "new",
            "high",
            "25000",
            "Met at SaaS Summit",
            "",
        ]
    )
    return out.getvalue()

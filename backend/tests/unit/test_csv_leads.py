import pytest

from app.core.exceptions import AppError
from app.modules.imports.csv_leads import MAX_ROWS, decode, normalize_header, parse, template


def test_header_aliases() -> None:
    assert normalize_header(" First Name ") == "first_name"
    assert normalize_header("Company") == "company_name"
    assert normalize_header("E-mail") == "email"
    assert normalize_header("Lead Source") == "source"


def test_parses_valid_rows_and_reports_bad_ones() -> None:
    text = (
        "First Name,Last Name,Email,Lead Source,Priority,Value,Owner,Favourite colour\n"
        'Priya,Shah,PRIYA@x.example.com,Referral,HIGH,"$25,000",,blue\n'
        "No,Email,,website,,,,\n"
        ",Missing,first@x.example.com,,,,,\n"
        "Bad,Email,not-an-email,,,,,\n"
        "Bad,Source,b@x.example.com,carrier pigeon,,,,\n"
        ",,,,,,,\n"
    )
    result = parse(text)
    assert result.total_rows == 5
    assert [r.row for r in result.rows] == [2, 3]
    first = result.rows[0].data
    assert first.email == "priya@x.example.com"
    assert first.source.value == "referral"
    assert first.priority.value == "high"
    assert str(first.estimated_value) == "25000"
    assert {(e.row, e.field) for e in result.errors} == {
        (4, "first_name"),
        (5, "email"),
        (6, "source"),
    }
    assert result.ignored_columns == ["Favourite colour"]


def test_converted_status_is_rejected() -> None:
    result = parse("first_name,last_name,status\nA,B,converted\n")
    assert result.rows == []
    assert result.errors[0].field == "status"


def test_missing_required_column() -> None:
    with pytest.raises(AppError, match="last_name"):
        parse("first_name,email\nA,a@x.example.com\n")


def test_row_limit() -> None:
    body = "first_name,last_name\n" + "A,B\n" * (MAX_ROWS + 1)
    with pytest.raises(AppError, match="Too many rows"):
        parse(body)


def test_decodes_bom_and_windows_encoding() -> None:
    assert decode("﻿first_name".encode()) == "first_name"
    assert decode("Zoë".encode("cp1252")) == "Zoë"


def test_template_round_trips() -> None:
    result = parse(template())
    assert len(result.rows) == 1 and not result.errors

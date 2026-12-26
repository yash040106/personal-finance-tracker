"""Tests for input validators."""

from __future__ import annotations

from datetime import date

import pytest

from exceptions import ValidationError
from utils import dates
from utils.dates import Period, month_bounds
from utils.validators import (
    build_transaction_filter,
    parse_date,
    resolve_month_year,
    validate_category,
    validate_description,
    validate_month,
    validate_transaction_id,
    validate_transaction_type,
    validate_year,
)


def test_parse_date_accepts_iso_dates():
    assert parse_date("2026-12-31") == date(2026, 12, 31)
    assert parse_date("2028-02-29") == date(2028, 2, 29)  # leap day
    assert parse_date(date(2026, 1, 5)) == date(2026, 1, 5)


@pytest.mark.parametrize(
    "text",
    [
        "2026-13-01",
        "2026-02-30",
        "2027-02-29",
        "31-12-2026",
        "2026/12/31",
        "2026-1-5",
        "20261231",
        "2026-W01-1",
        "tomorrow",
        "",
        "2026-12-31 10:00",
    ],
)
def test_parse_date_rejects_everything_else(text):
    with pytest.raises(ValidationError, match="YYYY-MM-DD|calendar date"):
        parse_date(text)


def test_transaction_type_is_case_insensitive_and_strict():
    assert validate_transaction_type(" Expense ") == "expense"
    with pytest.raises(ValidationError, match="Invalid transaction type"):
        validate_transaction_type("transfer")


def test_category_is_matched_case_insensitively_and_normalized():
    assert validate_category("food", "expense") == "Food"
    assert validate_category(" SALARY ", "income") == "Salary"
    assert validate_category("other", "income") == "Other"
    assert validate_category("other", "expense") == "Other"


@pytest.mark.parametrize(
    ("category", "kind"),
    [
        ("Food", "income"),
        ("Salary", "expense"),
        ("Overall", "expense"),
        ("Overall", "income"),
        ("Gambling", "expense"),
        ("", "income"),
    ],
)
def test_category_must_fit_the_transaction_type(category, kind):
    with pytest.raises(ValidationError, match="not valid for"):
        validate_category(category, kind)


def test_description_is_trimmed_optional_and_length_limited():
    assert validate_description("  Lunch  ") == "Lunch"
    assert validate_description(None) == ""
    assert validate_description("   ") == ""
    with pytest.raises(ValidationError, match="too long"):
        validate_description("x" * 201)


@pytest.mark.parametrize("value", ["1", 12, " 7 "])
def test_valid_ids_and_months(value):
    assert validate_transaction_id(value) >= 1
    assert 1 <= validate_month(7) <= 12


@pytest.mark.parametrize("value", ["0", "-1", "abc", "1.5", "", True, "1e2"])
def test_invalid_transaction_ids(value):
    with pytest.raises(ValidationError):
        validate_transaction_id(value)


@pytest.mark.parametrize("value", ["0", "13", "-1", "x", "1.0"])
def test_invalid_months(value):
    with pytest.raises(ValidationError, match="Month"):
        validate_month(value)


@pytest.mark.parametrize("value", ["1899", "10000", "abc", "-2026"])
def test_invalid_years(value):
    with pytest.raises(ValidationError, match="Year"):
        validate_year(value)


def test_resolve_month_year_defaults_to_today(monkeypatch):
    monkeypatch.setattr(dates, "today", lambda: date(2027, 3, 9))
    monkeypatch.setattr("utils.validators.today", lambda: date(2027, 3, 9))
    assert resolve_month_year(None, None) == (3, 2027)
    assert resolve_month_year("5", None) == (5, 2027)
    assert resolve_month_year(None, "2030") == (3, 2030)


def test_month_bounds_handle_leap_years():
    assert month_bounds(2028, 2) == (date(2028, 2, 1), date(2028, 2, 29))
    assert month_bounds(2027, 2) == (date(2027, 2, 1), date(2027, 2, 28))
    assert month_bounds(2026, 12) == (date(2026, 12, 1), date(2026, 12, 31))


def test_period_from_selection(monkeypatch):
    monkeypatch.setattr(dates, "today", lambda: date(2026, 6, 1))
    assert Period.from_selection(None, None) == Period(None, None, "All time")
    assert Period.from_selection(None, 2026).label == "Year 2026"
    assert Period.from_selection(3, None).label == "March 2026"
    assert Period.from_selection(12, 2026).start == date(2026, 12, 1)


def test_filter_combines_compatible_options():
    result = build_transaction_filter(
        transaction_type="expense",
        category="food",
        from_date="2026-12-01",
        to_date="2026-12-31",
        search="  lunch ",
    )
    assert result.transaction_type == "expense"
    assert result.category == "Food"
    assert result.start_date == date(2026, 12, 1)
    assert result.end_date == date(2026, 12, 31)
    assert result.search == "lunch"


def test_filter_month_and_year_become_a_date_range():
    result = build_transaction_filter(month="2", year="2028")
    assert (result.start_date, result.end_date) == (date(2028, 2, 1), date(2028, 2, 29))
    year_only = build_transaction_filter(year="2026")
    assert year_only.start_date == date(2026, 1, 1)
    assert year_only.end_date == date(2026, 12, 31)


def test_filter_rejects_incompatible_combinations():
    with pytest.raises(ValidationError, match="cannot be combined"):
        build_transaction_filter(from_date="2026-01-01", month="1")
    with pytest.raises(ValidationError, match="after end date"):
        build_transaction_filter(from_date="2026-12-31", to_date="2026-12-01")
    with pytest.raises(ValidationError, match="not valid for"):
        build_transaction_filter(transaction_type="income", category="food")
    with pytest.raises(ValidationError, match="Unknown category"):
        build_transaction_filter(category="nonsense")


def test_filter_category_without_type_accepts_either_kind():
    assert build_transaction_filter(category="salary").category == "Salary"
    assert build_transaction_filter(category="food").category == "Food"

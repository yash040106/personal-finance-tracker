"""Input validation. Every function either returns a clean value or raises
ValidationError with a message that explains how to fix the input."""

from __future__ import annotations

import re
from datetime import date, datetime

from config import (
    CATEGORIES_BY_TYPE,
    EXPENSE_CATEGORIES,
    INCOME_CATEGORIES,
    MAX_DESCRIPTION_LENGTH,
    MAX_YEAR,
    MIN_YEAR,
    TRANSACTION_TYPES,
)
from exceptions import ValidationError
from models.transaction import TransactionFilter
from utils.dates import Period, today

_DATE_PATTERN = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")
_INTEGER_PATTERN = re.compile(r"[0-9]+")


def _canonical(value: str, options: tuple[str, ...]) -> str | None:
    """Return the option matching ``value`` ignoring case and spaces, or None."""
    lookup = {option.lower(): option for option in options}
    return lookup.get(str(value).strip().lower())


def _parse_integer(value: str | int, label: str) -> int:
    """Parse a whole number from text or int, rejecting everything else."""
    if isinstance(value, bool):
        raise ValidationError(f"{label} must be a whole number.")
    if isinstance(value, int):
        return value
    text = str(value).strip()
    if not _INTEGER_PATTERN.fullmatch(text):
        raise ValidationError(f"{label} must be a whole number, got '{text}'.")
    return int(text)


def validate_transaction_id(value: str | int) -> int:
    """Return a positive integer transaction ID."""
    number = _parse_integer(value, "Transaction ID")
    if number < 1:
        raise ValidationError("Transaction ID must be a positive whole number.")
    return number


def validate_transaction_type(value: str) -> str:
    """Return ``income`` or ``expense`` (case-insensitive input)."""
    matched = _canonical(value, TRANSACTION_TYPES)
    if matched is None:
        raise ValidationError(
            f"Invalid transaction type '{value}'. Choose one of: "
            f"{', '.join(TRANSACTION_TYPES)}."
        )
    return matched


def validate_category(category: str, transaction_type: str) -> str:
    """Return the canonical category name if it fits the transaction type (BR-05)."""
    allowed = CATEGORIES_BY_TYPE[transaction_type]
    matched = _canonical(category, allowed)
    if matched is None:
        raise ValidationError(
            f"Category '{category}' is not valid for {transaction_type} "
            f"transactions. Valid {transaction_type} categories: "
            f"{', '.join(allowed)}."
        )
    return matched


def validate_filter_category(category: str, transaction_type: str | None) -> str:
    """Validate a category used as a filter; the type is optional here."""
    if transaction_type is not None:
        return validate_category(category, transaction_type)
    every_category = tuple(dict.fromkeys(INCOME_CATEGORIES + EXPENSE_CATEGORIES))
    matched = _canonical(category, every_category)
    if matched is None:
        raise ValidationError(
            f"Unknown category '{category}'. Valid categories: "
            f"{', '.join(every_category)}."
        )
    return matched


def validate_description(value: str | None) -> str:
    """Trim whitespace; ``None`` becomes an empty string (description is optional)."""
    if value is None:
        return ""
    text = value.strip()
    if len(text) > MAX_DESCRIPTION_LENGTH:
        raise ValidationError(
            f"Description is too long ({len(text)} characters). "
            f"The maximum is {MAX_DESCRIPTION_LENGTH}."
        )
    return text


def parse_date(value: str | date, field: str = "date") -> date:
    """Parse a strict ``YYYY-MM-DD`` calendar date (BR-06)."""
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    text = str(value).strip()
    if not _DATE_PATTERN.fullmatch(text):
        raise ValidationError(
            f"Invalid {field} '{text}'. Use the YYYY-MM-DD format, "
            "for example 2026-12-31."
        )
    try:
        return datetime.strptime(text, "%Y-%m-%d").date()
    except ValueError:
        raise ValidationError(
            f"Invalid {field} '{text}'. That is not a real calendar date."
        ) from None


def validate_month(value: str | int) -> int:
    """Return a month number from 1 to 12."""
    month = _parse_integer(value, "Month")
    if not 1 <= month <= 12:
        raise ValidationError(f"Month must be a number from 1 to 12, got {month}.")
    return month


def validate_year(value: str | int) -> int:
    """Return a four-digit year within the supported range."""
    year = _parse_integer(value, "Year")
    if not MIN_YEAR <= year <= MAX_YEAR:
        raise ValidationError(f"Year must be between {MIN_YEAR} and {MAX_YEAR}.")
    return year


def resolve_month_year(
    month: str | int | None, year: str | int | None
) -> tuple[int, int]:
    """Validate a month and year, defaulting missing values to the current ones."""
    current = today()
    valid_month = current.month if month is None else validate_month(month)
    valid_year = current.year if year is None else validate_year(year)
    return valid_month, valid_year


def validate_date_range(start: date | None, end: date | None) -> None:
    """Ensure a start date is not after the end date."""
    if start is not None and end is not None and start > end:
        raise ValidationError(
            f"Start date {start.isoformat()} is after end date {end.isoformat()}."
        )


def build_transaction_filter(
    transaction_type: str | None = None,
    category: str | None = None,
    from_date: str | None = None,
    to_date: str | None = None,
    month: str | int | None = None,
    year: str | int | None = None,
    search: str | None = None,
) -> TransactionFilter:
    """Validate raw filter inputs and combine them into one TransactionFilter."""
    has_range = from_date is not None or to_date is not None
    has_period = month is not None or year is not None
    if has_range and has_period:
        raise ValidationError(
            "A date range (from/to) cannot be combined with a month/year filter."
        )
    valid_type = (
        validate_transaction_type(transaction_type)
        if transaction_type is not None
        else None
    )
    valid_category = (
        validate_filter_category(category, valid_type) if category is not None else None
    )
    start = parse_date(from_date, "start date") if from_date is not None else None
    end = parse_date(to_date, "end date") if to_date is not None else None
    validate_date_range(start, end)
    if has_period:
        period = Period.from_selection(
            validate_month(month) if month is not None else None,
            validate_year(year) if year is not None else None,
        )
        start, end = period.start, period.end
    search_text = search.strip() if search is not None else ""
    return TransactionFilter(
        transaction_type=valid_type,
        category=valid_category,
        start_date=start,
        end_date=end,
        search=search_text or None,
    )

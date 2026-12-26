"""Date helpers: today, timestamps, month boundaries and reporting periods."""

from __future__ import annotations

import calendar
from dataclasses import dataclass
from datetime import date, datetime


def today() -> date:
    """Return today's local date (a function so tests can replace it)."""
    return date.today()


def timestamp_now() -> str:
    """Return the current local time as an ISO string, e.g. 2026-12-17T10:30:00."""
    return datetime.now().isoformat(timespec="seconds")


def month_bounds(year: int, month: int) -> tuple[date, date]:
    """Return the first and last calendar day of a month (leap years handled)."""
    last_day = calendar.monthrange(year, month)[1]
    return date(year, month, 1), date(year, month, last_day)


def year_bounds(year: int) -> tuple[date, date]:
    """Return January 1 and December 31 of a year."""
    return date(year, 1, 1), date(year, 12, 31)


def month_label(year: int, month: int) -> str:
    """Return a label such as ``December 2026``."""
    return f"{calendar.month_name[month]} {year}"


@dataclass(frozen=True)
class Period:
    """An inclusive date range plus a human-readable label.

    ``start`` and ``end`` are ``None`` for the "all time" period.
    """

    start: date | None
    end: date | None
    label: str

    @classmethod
    def from_selection(cls, month: int | None, year: int | None) -> Period:
        """Build a period from already-validated month and year values.

        * neither given -> all time
        * year only     -> the whole year
        * month only    -> that month of the current year
        * both          -> that month
        """
        if month is None and year is None:
            return cls(None, None, "All time")
        if month is None:
            assert year is not None
            start, end = year_bounds(year)
            return cls(start, end, f"Year {year}")
        chosen_year = year if year is not None else today().year
        start, end = month_bounds(chosen_year, month)
        return cls(start, end, month_label(chosen_year, month))

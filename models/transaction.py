"""Transaction domain models."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date


@dataclass(frozen=True)
class Transaction:
    """One income or expense record.

    ``amount_paise`` is always a positive integer (BR-01, BR-02). ``id`` is
    ``None`` until the database assigns one. The class is frozen, so a stored
    record is never modified in place; updates create a new object.
    """

    id: int | None
    amount_paise: int
    type: str
    category: str
    description: str
    transaction_date: date
    created_at: str


@dataclass(frozen=True)
class TransactionFilter:
    """Optional conditions used to select transactions (all must match)."""

    transaction_type: str | None = None
    category: str | None = None
    start_date: date | None = None
    end_date: date | None = None
    search: str | None = None

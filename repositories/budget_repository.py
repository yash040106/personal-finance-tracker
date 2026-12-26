"""Data access for the ``budgets`` table."""

from __future__ import annotations

import sqlite3

from config import OVERALL_BUDGET_CATEGORY
from database import Database
from models.budget import Budget

_COLUMNS = "id, category, amount_paise, month, year"


def _to_budget(row: sqlite3.Row) -> Budget:
    """Convert a database row into a Budget model."""
    return Budget(
        id=row["id"],
        category=row["category"],
        amount_paise=row["amount_paise"],
        month=row["month"],
        year=row["year"],
    )


class BudgetRepository:
    """Create, update and read monthly budgets."""

    def __init__(self, database: Database) -> None:
        self._database = database

    def upsert(
        self, category: str, amount_paise: int, month: int, year: int
    ) -> tuple[Budget, bool]:
        """Insert a budget, or update the existing one for the same key.

        The existence check, the write and the read-back all happen in a single
        transaction. Returns ``(budget, created)`` where ``created`` is False
        when an existing budget was updated.
        """
        key = (category, month, year)
        with self._database.transaction() as connection:
            existing = connection.execute(
                "SELECT id FROM budgets WHERE category = ? AND month = ? AND year = ?",
                key,
            ).fetchone()
            connection.execute(
                "INSERT INTO budgets (category, amount_paise, month, year) "
                "VALUES (?, ?, ?, ?) "
                "ON CONFLICT (category, month, year) "
                "DO UPDATE SET amount_paise = excluded.amount_paise",
                (category, amount_paise, month, year),
            )
            row = connection.execute(
                f"SELECT {_COLUMNS} FROM budgets "
                "WHERE category = ? AND month = ? AND year = ?",
                key,
            ).fetchone()
        return _to_budget(row), existing is None

    def get(self, category: str, month: int, year: int) -> Budget | None:
        """Return the budget for one category/month/year, or None."""
        with self._database.read() as connection:
            row = connection.execute(
                f"SELECT {_COLUMNS} FROM budgets "
                "WHERE category = ? AND month = ? AND year = ?",
                (category, month, year),
            ).fetchone()
        return _to_budget(row) if row else None

    def list_for_month(self, month: int, year: int) -> list[Budget]:
        """Return all budgets for a month: Overall first, then A-Z by category."""
        with self._database.read() as connection:
            rows = connection.execute(
                f"SELECT {_COLUMNS} FROM budgets WHERE month = ? AND year = ? "
                "ORDER BY CASE WHEN category = ? THEN 0 ELSE 1 END, category",
                (month, year, OVERALL_BUDGET_CATEGORY),
            ).fetchall()
        return [_to_budget(row) for row in rows]

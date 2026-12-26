"""Data access for the ``transactions`` table.

All SQL uses ``?`` placeholders for values. The only text ever joined into a
query is built from fixed, hard-coded fragments, never from user input.
"""

from __future__ import annotations

import sqlite3
from dataclasses import replace
from datetime import date

from config import EXPENSE
from database import Database
from exceptions import DatabaseError
from models.summary import PeriodTotals
from models.transaction import Transaction, TransactionFilter

_COLUMNS = "id, amount_paise, type, category, description, transaction_date, created_at"


def _escape_like(text: str) -> str:
    """Escape LIKE wildcards so a search for '50%' matches a literal percent."""
    return text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def _build_where(
    transaction_filter: TransactionFilter | None, force_type: str | None = None
) -> tuple[str, list[object]]:
    """Turn a filter into a ``WHERE`` clause and its parameter list."""
    clauses: list[str] = []
    params: list[object] = []
    chosen = transaction_filter or TransactionFilter()
    transaction_type = force_type or chosen.transaction_type
    if transaction_type:
        clauses.append("type = ?")
        params.append(transaction_type)
    if chosen.category:
        clauses.append("category = ?")
        params.append(chosen.category)
    if chosen.start_date:
        clauses.append("transaction_date >= ?")
        params.append(chosen.start_date.isoformat())
    if chosen.end_date:
        clauses.append("transaction_date <= ?")
        params.append(chosen.end_date.isoformat())
    if chosen.search:
        clauses.append("description LIKE ? ESCAPE '\\'")
        params.append(f"%{_escape_like(chosen.search)}%")
    where = f" WHERE {' AND '.join(clauses)}" if clauses else ""
    return where, params


def _to_transaction(row: sqlite3.Row) -> Transaction:
    """Convert a database row into a Transaction model."""
    try:
        parsed_date = date.fromisoformat(row["transaction_date"])
    except ValueError as exc:
        raise DatabaseError(
            "A stored transaction has an invalid date; the database may have "
            "been edited by hand."
        ) from exc
    return Transaction(
        id=row["id"],
        amount_paise=row["amount_paise"],
        type=row["type"],
        category=row["category"],
        description=row["description"] or "",
        transaction_date=parsed_date,
        created_at=row["created_at"],
    )


class TransactionRepository:
    """Create, read, update, delete and aggregate transactions."""

    def __init__(self, database: Database) -> None:
        self._database = database

    def add(self, transaction: Transaction) -> Transaction:
        """Insert a transaction and return it with its new database ID."""
        with self._database.transaction() as connection:
            cursor = connection.execute(
                "INSERT INTO transactions (amount_paise, type, category, "
                "description, transaction_date, created_at) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                (
                    transaction.amount_paise,
                    transaction.type,
                    transaction.category,
                    transaction.description,
                    transaction.transaction_date.isoformat(),
                    transaction.created_at,
                ),
            )
            new_id = cursor.lastrowid
        return replace(transaction, id=new_id)

    def get(self, transaction_id: int) -> Transaction | None:
        """Return one transaction by ID, or None if it does not exist."""
        with self._database.read() as connection:
            row = connection.execute(
                f"SELECT {_COLUMNS} FROM transactions WHERE id = ?",
                (transaction_id,),
            ).fetchone()
        return _to_transaction(row) if row else None

    def find(
        self, transaction_filter: TransactionFilter | None = None
    ) -> list[Transaction]:
        """Return matching transactions, newest date first, then newest ID first."""
        where, params = _build_where(transaction_filter)
        query = (
            f"SELECT {_COLUMNS} FROM transactions{where} "
            "ORDER BY transaction_date DESC, id DESC"
        )
        with self._database.read() as connection:
            rows = connection.execute(query, params).fetchall()
        return [_to_transaction(row) for row in rows]

    def update(self, transaction: Transaction) -> bool:
        """Overwrite an existing transaction. Returns False if the ID is unknown."""
        with self._database.transaction() as connection:
            cursor = connection.execute(
                "UPDATE transactions SET amount_paise = ?, type = ?, category = ?, "
                "description = ?, transaction_date = ? WHERE id = ?",
                (
                    transaction.amount_paise,
                    transaction.type,
                    transaction.category,
                    transaction.description,
                    transaction.transaction_date.isoformat(),
                    transaction.id,
                ),
            )
            return cursor.rowcount > 0

    def delete(self, transaction_id: int) -> bool:
        """Delete by ID. Returns True only if a row was actually removed."""
        with self._database.transaction() as connection:
            cursor = connection.execute(
                "DELETE FROM transactions WHERE id = ?", (transaction_id,)
            )
            return cursor.rowcount > 0

    def totals(
        self, transaction_filter: TransactionFilter | None = None
    ) -> PeriodTotals:
        """Sum income and expenses (in paise) and count rows, in one query."""
        where, params = _build_where(transaction_filter)
        query = (
            "SELECT "
            "COALESCE(SUM(CASE WHEN type = 'income' THEN amount_paise END), 0), "
            "COALESCE(SUM(CASE WHEN type = 'expense' THEN amount_paise END), 0), "
            "COUNT(*), "
            "COALESCE(SUM(CASE WHEN type = 'expense' THEN 1 END), 0) "
            f"FROM transactions{where}"
        )
        with self._database.read() as connection:
            row = connection.execute(query, params).fetchone()
        return PeriodTotals(row[0], row[1], row[2], row[3])

    def sum_expenses(self, transaction_filter: TransactionFilter | None = None) -> int:
        """Total of expense transactions (paise) matching the filter."""
        where, params = _build_where(transaction_filter, force_type=EXPENSE)
        query = f"SELECT COALESCE(SUM(amount_paise), 0) FROM transactions{where}"
        with self._database.read() as connection:
            return int(connection.execute(query, params).fetchone()[0])

    def highest_expense(
        self, transaction_filter: TransactionFilter | None = None
    ) -> Transaction | None:
        """Largest expense; ties go to the most recent date, then highest ID."""
        where, params = _build_where(transaction_filter, force_type=EXPENSE)
        query = (
            f"SELECT {_COLUMNS} FROM transactions{where} "
            "ORDER BY amount_paise DESC, transaction_date DESC, id DESC LIMIT 1"
        )
        with self._database.read() as connection:
            row = connection.execute(query, params).fetchone()
        return _to_transaction(row) if row else None

    def expense_totals_by_category(
        self, transaction_filter: TransactionFilter | None = None
    ) -> list[tuple[str, int, int]]:
        """Return ``(category, total_paise, count)`` rows, biggest total first."""
        where, params = _build_where(transaction_filter, force_type=EXPENSE)
        query = (
            "SELECT category, SUM(amount_paise) AS total, COUNT(*) "
            f"FROM transactions{where} GROUP BY category "
            "ORDER BY total DESC, category ASC"
        )
        with self._database.read() as connection:
            rows = connection.execute(query, params).fetchall()
        return [(row[0], int(row[1]), int(row[2])) for row in rows]

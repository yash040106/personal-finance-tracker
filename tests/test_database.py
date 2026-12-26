"""Tests for schema creation, constraints, persistence, rollback and SQL safety."""

from __future__ import annotations

import sqlite3
from datetime import date

import pytest

from database import SCHEMA_VERSION, Database
from exceptions import DatabaseError
from models.transaction import Transaction
from repositories.transaction_repository import TransactionRepository
from services.transaction_service import TransactionService
from tests.helpers import add


def _raw(db: Database) -> sqlite3.Connection:
    return sqlite3.connect(db.path)


def _count(db: Database, table: str = "transactions") -> int:
    with db.read() as connection:
        return connection.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]


# --- Initialization -------------------------------------------------------------
def test_initialize_creates_tables_and_indexes(database):
    with database.read() as connection:
        names = {
            row[0]
            for row in connection.execute(
                "SELECT name FROM sqlite_master WHERE type IN ('table', 'index')"
            )
        }
    assert {"transactions", "budgets"} <= names
    assert {
        "idx_transactions_date",
        "idx_transactions_type",
        "idx_transactions_category",
    } <= names


def test_schema_version_is_recorded(database):
    with database.read() as connection:
        assert connection.execute("PRAGMA user_version").fetchone()[0] == SCHEMA_VERSION


def test_initialize_creates_missing_folders(tmp_path):
    db = Database(tmp_path / "a" / "b" / "finance.db")
    db.initialize()
    assert db.path.exists()


def test_initialize_twice_is_safe_and_keeps_data(database, transactions):
    saved = add(transactions, "expense", "10", "food")
    database.initialize()
    database.initialize()
    assert transactions.list_transactions() == [saved]


def test_newer_schema_version_is_refused(tmp_path):
    path = tmp_path / "future.db"
    connection = sqlite3.connect(path)
    connection.execute(f"PRAGMA user_version = {SCHEMA_VERSION + 1}")
    connection.close()
    with pytest.raises(DatabaseError, match="newer version"):
        Database(path).initialize()


def test_corrupted_file_gives_a_clear_error(tmp_path):
    path = tmp_path / "broken.db"
    path.write_bytes(b"this is definitely not a sqlite database" * 50)
    with pytest.raises(DatabaseError, match="corrupted"):
        Database(path).initialize()
    assert path.read_bytes().startswith(b"this is definitely")  # file left alone


def test_unusable_location_gives_a_clear_error(tmp_path):
    blocker = tmp_path / "afile"
    blocker.write_text("I am a file, not a folder")
    with pytest.raises(DatabaseError, match="Could not open"):
        Database(blocker / "finance.db").initialize()


def test_database_errors_do_not_leak_the_path(tmp_path):
    blocker = tmp_path / "secret-folder-name"
    blocker.write_text("x")
    with pytest.raises(DatabaseError) as info:
        Database(blocker / "finance.db").initialize()
    assert "secret-folder-name" not in str(info.value)


# --- Persistence ----------------------------------------------------------------
def test_data_persists_after_reopening_the_database(tmp_path):
    first = Database(tmp_path / "keep.db")
    first.initialize()
    saved = add(TransactionService(first), "income", "123.45", "salary")
    del first  # "close" the application

    reopened = Database(tmp_path / "keep.db")
    reopened.initialize()
    assert TransactionService(reopened).get_transaction(saved.id) == saved


def test_budgets_persist_after_reopening(tmp_path):
    from services.budget_service import BudgetService

    first = Database(tmp_path / "keep.db")
    first.initialize()
    BudgetService(first).set_budget("500", "food", 12, 2026)
    second = Database(tmp_path / "keep.db")
    assert (
        BudgetService(second).get_budget_statuses(12, 2026)[0].budget.amount_paise
        == 50000
    )


# --- Constraints (the database refuses bad data even if the Python code did not) ----
def _insert_transaction(
    connection, amount=100, kind="expense", category="Food", when="2026-12-01"
):
    connection.execute(
        "INSERT INTO transactions (amount_paise, type, category, description, "
        "transaction_date, created_at) VALUES (?, ?, ?, ?, ?, ?)",
        (amount, kind, category, "", when, "2026-12-01T00:00:00"),
    )


@pytest.mark.parametrize(
    "kwargs",
    [
        {"amount": 0},
        {"amount": -5},
        {"kind": "transfer"},
        {"category": ""},
        {"category": "   "},
        {"when": "12/01/2026"},
        {"when": "2026-1-5"},
        {"when": ""},
    ],
)
def test_transaction_constraints(database, kwargs):
    connection = _raw(database)
    with pytest.raises(sqlite3.IntegrityError):
        _insert_transaction(connection, **kwargs)
    connection.close()
    assert _count(database) == 0


def test_valid_row_passes_the_constraints(database):
    connection = _raw(database)
    _insert_transaction(connection)
    connection.commit()
    connection.close()
    assert _count(database) == 1


def _insert_budget(connection, category="Food", amount=100, month=12, year=2026):
    connection.execute(
        "INSERT INTO budgets (category, amount_paise, month, year) VALUES (?, ?, ?, ?)",
        (category, amount, month, year),
    )


@pytest.mark.parametrize(
    "kwargs",
    [
        {"amount": 0},
        {"amount": -1},
        {"month": 0},
        {"month": 13},
        {"year": 1000},
        {"category": ""},
    ],
)
def test_budget_constraints(database, kwargs):
    connection = _raw(database)
    with pytest.raises(sqlite3.IntegrityError):
        _insert_budget(connection, **kwargs)
    connection.close()


def test_budget_unique_constraint(database):
    connection = _raw(database)
    _insert_budget(connection)
    with pytest.raises(sqlite3.IntegrityError):
        _insert_budget(connection)
    _insert_budget(connection, month=11)  # a different month is fine
    connection.close()


def test_amounts_are_stored_as_integers(database, transactions):
    add(transactions, "expense", "150.50", "food")
    connection = _raw(database)
    value, kind = connection.execute(
        "SELECT amount_paise, typeof(amount_paise) FROM transactions"
    ).fetchone()
    connection.close()
    assert (value, kind) == (15050, "integer")


# --- Commit and rollback ----------------------------------------------------------
def test_transaction_commits_on_success(database):
    with database.transaction() as connection:
        _insert_transaction(connection)
        _insert_transaction(connection)
    assert _count(database) == 2


def test_transaction_rolls_back_everything_on_error(database):
    with pytest.raises(RuntimeError):
        with database.transaction() as connection:
            _insert_transaction(connection)
            _insert_transaction(connection)
            raise RuntimeError("something went wrong half-way")
    assert _count(database) == 0


def test_database_error_inside_transaction_rolls_back_earlier_statements(database):
    with pytest.raises(DatabaseError, match="database rule"):
        with database.transaction() as connection:
            _insert_transaction(connection)  # valid, but must be undone
            _insert_transaction(connection, amount=0)  # violates CHECK
    assert _count(database) == 0


def test_repository_rejects_invalid_row_and_leaves_no_partial_data(database):
    repository = TransactionRepository(database)
    bad = Transaction(None, 0, "expense", "Food", "", date(2026, 12, 1), "now")
    with pytest.raises(DatabaseError):
        repository.add(bad)
    assert _count(database) == 0


def test_failed_update_leaves_the_stored_row_unchanged(database, transactions):
    saved = add(transactions, "expense", "10", "food")
    repository = TransactionRepository(database)
    broken = Transaction(
        saved.id, -1, "expense", "Food", "", saved.transaction_date, saved.created_at
    )
    with pytest.raises(DatabaseError):
        repository.update(broken)
    assert transactions.get_transaction(saved.id) == saved


def test_connections_are_closed_so_the_file_can_be_removed(tmp_path):
    db = Database(tmp_path / "close.db")
    db.initialize()
    add(TransactionService(db), "expense", "1", "food")
    (tmp_path / "close.db").unlink()  # fails on Windows if a connection leaked


# --- SQL injection safety -----------------------------------------------------------
HOSTILE = "x'); DROP TABLE transactions; --"


def test_hostile_description_is_stored_as_plain_text(database, transactions):
    saved = add(transactions, "expense", "5", "food", description=HOSTILE)
    assert transactions.get_transaction(saved.id).description == HOSTILE
    assert _count(database) == 1


def test_hostile_search_text_cannot_alter_the_query(database, transactions):
    from utils.validators import build_transaction_filter

    add(transactions, "expense", "5", "food", description="Lunch")
    result = transactions.list_transactions(build_transaction_filter(search=HOSTILE))
    assert result == []
    assert _count(database) == 1
    for text in ("' OR '1'='1", "%' OR 1=1 --"):
        assert (
            transactions.list_transactions(build_transaction_filter(search=text)) == []
        )

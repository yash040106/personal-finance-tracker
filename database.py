"""SQLite connection handling, schema creation and safe transactions.

This module is the only place that opens database connections. Repositories
(``repositories/``) borrow connections from here, so commit, rollback and
error translation are implemented exactly once.
"""

from __future__ import annotations

import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from config import MAX_YEAR, MIN_YEAR
from exceptions import DatabaseError

SCHEMA_VERSION = 1

_SCHEMA_STATEMENTS: tuple[str, ...] = (
    """
    CREATE TABLE IF NOT EXISTS transactions (
        id               INTEGER PRIMARY KEY AUTOINCREMENT,
        amount_paise     INTEGER NOT NULL CHECK (amount_paise > 0),
        type             TEXT    NOT NULL CHECK (type IN ('income', 'expense')),
        category         TEXT    NOT NULL CHECK (length(trim(category)) > 0),
        description      TEXT,
        transaction_date TEXT    NOT NULL CHECK (
            transaction_date GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]'
        ),
        created_at       TEXT    NOT NULL
    )
    """,
    f"""
    CREATE TABLE IF NOT EXISTS budgets (
        id           INTEGER PRIMARY KEY AUTOINCREMENT,
        category     TEXT    NOT NULL CHECK (length(trim(category)) > 0),
        amount_paise INTEGER NOT NULL CHECK (amount_paise > 0),
        month        INTEGER NOT NULL CHECK (month BETWEEN 1 AND 12),
        year         INTEGER NOT NULL CHECK (year BETWEEN {MIN_YEAR} AND {MAX_YEAR}),
        UNIQUE (category, month, year)
    )
    """,
    "CREATE INDEX IF NOT EXISTS idx_transactions_date "
    "ON transactions (transaction_date)",
    "CREATE INDEX IF NOT EXISTS idx_transactions_type ON transactions (type)",
    "CREATE INDEX IF NOT EXISTS idx_transactions_category "
    "ON transactions (category)",
)


def _translate_error(error: sqlite3.Error) -> DatabaseError:
    """Convert a low-level sqlite3 error into a friendly DatabaseError.

    The original exception stays attached through ``raise ... from`` so it is
    still available for debugging, but its raw text is never shown to users.
    """
    message = str(error).lower()
    if "not a database" in message or "malformed" in message:
        return DatabaseError(
            "The database file is corrupted or is not a valid SQLite database."
        )
    if "unable to open" in message:
        return DatabaseError(
            "Could not open the database file. Check that its folder exists and "
            "is writable, or choose another location with --db or PFT_DB_PATH."
        )
    if "locked" in message:
        return DatabaseError(
            "The database is locked by another program. Close it and try again."
        )
    if isinstance(error, sqlite3.IntegrityError):
        return DatabaseError("The change was rejected by a database rule.")
    return DatabaseError("A database error occurred.")


class Database:
    """A handle to one SQLite database file.

    The object stores only the file path. A fresh connection is opened for
    each ``read()`` or ``transaction()`` block and always closed afterwards,
    so no connection can leak and no file stays locked (important on Windows).
    """

    def __init__(self, path: str | Path) -> None:
        self._path = Path(path)

    @property
    def path(self) -> Path:
        """Location of the database file."""
        return self._path

    def _connect(self) -> sqlite3.Connection:
        """Open a configured connection, translating failures."""
        try:
            self._path.parent.mkdir(parents=True, exist_ok=True)
            connection = sqlite3.connect(self._path, timeout=5.0)
        except (sqlite3.Error, OSError) as exc:
            raise _translate_error(sqlite3.OperationalError("unable to open")) from exc
        connection.row_factory = sqlite3.Row
        try:
            connection.execute("PRAGMA foreign_keys = ON")
        except sqlite3.Error as exc:
            connection.close()
            raise _translate_error(exc) from exc
        return connection

    @contextmanager
    def read(self) -> Iterator[sqlite3.Connection]:
        """Yield a connection for read-only queries; always closes it."""
        connection = self._connect()
        try:
            yield connection
        except sqlite3.Error as exc:
            raise _translate_error(exc) from exc
        finally:
            connection.close()

    @contextmanager
    def transaction(self) -> Iterator[sqlite3.Connection]:
        """Yield a connection whose changes are all saved or all discarded.

        Leaving the ``with`` block normally commits. Any exception rolls the
        whole transaction back before it is re-raised, so a failed operation
        can never leave half-written data behind.
        """
        connection = self._connect()
        try:
            yield connection
            connection.commit()
        except sqlite3.Error as exc:
            connection.rollback()
            raise _translate_error(exc) from exc
        except BaseException:
            connection.rollback()
            raise
        finally:
            connection.close()

    def initialize(self) -> None:
        """Create tables and indexes if they do not exist yet.

        Safe to call on every start-up: every statement uses ``IF NOT EXISTS``,
        so existing records are never touched or deleted.
        """
        with self.transaction() as connection:
            version = connection.execute("PRAGMA user_version").fetchone()[0]
            if version > SCHEMA_VERSION:
                raise DatabaseError(
                    "This database was created by a newer version of the application."
                )
            for statement in _SCHEMA_STATEMENTS:
                connection.execute(statement)
            if version == 0:
                # PRAGMA cannot take bound parameters; SCHEMA_VERSION is a constant.
                connection.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")

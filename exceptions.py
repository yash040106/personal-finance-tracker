"""Application-specific exceptions.

Every error the application *expects* derives from ``FinanceTrackerError``.
Each carries an ``exit_code`` so the command-line layer can turn an exception
into a predictable process exit status without a chain of ``if`` statements.
"""

from __future__ import annotations

from config import EXIT_DATABASE, EXIT_ERROR, EXIT_EXPORT


class FinanceTrackerError(Exception):
    """Base class for all expected, user-facing application errors."""

    exit_code: int = EXIT_ERROR


class ValidationError(FinanceTrackerError):
    """User input is malformed or breaks a business rule."""


class NotFoundError(FinanceTrackerError):
    """A requested record (for example a transaction ID) does not exist."""


class DatabaseError(FinanceTrackerError):
    """The database is missing, locked, corrupted or rejected a change."""

    exit_code = EXIT_DATABASE


class ExportError(FinanceTrackerError):
    """A CSV export could not be written safely."""

    exit_code = EXIT_EXPORT

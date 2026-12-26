"""CSV export of transactions with safe file handling."""

from __future__ import annotations

import csv
import os
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import TextIO

from database import Database
from exceptions import ExportError
from models.transaction import Transaction, TransactionFilter
from repositories.transaction_repository import TransactionRepository
from utils.currency import paise_to_plain

CSV_HEADERS = ("Transaction ID", "Date", "Type", "Category", "Description", "Amount")

# Spreadsheet programs may run text starting with these characters as a formula.
_FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")


def _safe_cell(text: str) -> str:
    """Neutralize spreadsheet formula injection by prefixing an apostrophe."""
    return "'" + text if text.startswith(_FORMULA_PREFIXES) else text


def _reason(error: OSError) -> str:
    """Short, readable reason for a filesystem error."""
    return error.strerror or error.__class__.__name__


@dataclass(frozen=True)
class ExportResult:
    """Where the file was written and how many transactions it holds."""

    path: Path
    row_count: int


class ExportService:
    """Writes transactions to a CSV file without silently overwriting anything."""

    def __init__(self, database: Database) -> None:
        self._repository = TransactionRepository(database)

    def export_to_csv(
        self,
        output_path: str | Path,
        transaction_filter: TransactionFilter | None = None,
        overwrite: bool = False,
    ) -> ExportResult:
        """Export matching transactions (all of them by default) to ``output_path``.

        An existing file is only replaced when ``overwrite`` is True, and a
        replacement is written to a temporary file first so a failure can never
        destroy the old export. Amounts are written as plain rupee values such
        as ``150.50`` so spreadsheets treat them as numbers.
        """
        target = self._resolve_target(output_path, overwrite)
        rows = [
            self._to_row(item) for item in self._repository.find(transaction_filter)
        ]
        try:
            target.parent.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            raise ExportError(
                f"Could not create the output folder ({_reason(exc)})."
            ) from exc
        try:
            if overwrite:
                self._write_replacing(target, rows)
            else:
                self._write_new(target, rows)
        except FileExistsError as exc:
            raise ExportError(self._exists_message()) from exc
        except OSError as exc:
            raise ExportError(
                f"Could not write the export file ({_reason(exc)})."
            ) from exc
        return ExportResult(target, len(rows))

    @staticmethod
    def _exists_message() -> str:
        return (
            "The output file already exists. Use --overwrite to replace it, "
            "or choose a different file name."
        )

    def _resolve_target(self, output_path: str | Path, overwrite: bool) -> Path:
        """Validate the destination before doing any work."""
        if not str(output_path).strip():
            raise ExportError("The output path is empty.")
        target = Path(output_path).expanduser()
        if target.is_dir():
            raise ExportError("The output path is a folder. Give a file name.")
        if target.exists() and not overwrite:
            raise ExportError(self._exists_message())
        return target

    @staticmethod
    def _to_row(transaction: Transaction) -> list[str]:
        return [
            str(transaction.id),
            transaction.transaction_date.isoformat(),
            transaction.type,
            transaction.category,
            _safe_cell(transaction.description),
            paise_to_plain(transaction.amount_paise),
        ]

    @staticmethod
    def _write_rows(handle: TextIO, rows: list[list[str]]) -> None:
        writer = csv.writer(handle)
        writer.writerow(CSV_HEADERS)
        writer.writerows(rows)

    def _write_new(self, target: Path, rows: list[list[str]]) -> None:
        """Create a brand-new file; mode "x" refuses to touch an existing one."""
        handle = target.open("x", newline="", encoding="utf-8")
        try:
            with handle:
                self._write_rows(handle, rows)
        except BaseException:
            target.unlink(missing_ok=True)  # remove the partial file we created
            raise

    def _write_replacing(self, target: Path, rows: list[list[str]]) -> None:
        """Write to a temp file in the same folder, then atomically swap it in."""
        descriptor, temp_name = tempfile.mkstemp(
            dir=target.parent, prefix=".export-", suffix=".tmp"
        )
        temp_path = Path(temp_name)
        try:
            with os.fdopen(descriptor, "w", newline="", encoding="utf-8") as handle:
                self._write_rows(handle, rows)
            os.replace(temp_path, target)
        except BaseException:
            temp_path.unlink(missing_ok=True)
            raise

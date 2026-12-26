"""Shared pytest fixtures. Every test gets its own temporary database."""

from __future__ import annotations

from pathlib import Path

import pytest

from database import Database
from services.budget_service import BudgetService
from services.export_service import ExportService
from services.report_service import ReportService
from services.transaction_service import TransactionService


@pytest.fixture(autouse=True)
def protect_real_database(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Safety net: even a test that forgets --db can never touch real data."""
    monkeypatch.setenv("PFT_DB_PATH", str(tmp_path / "safety-net.db"))


@pytest.fixture
def database(tmp_path: Path) -> Database:
    """A freshly initialized database in a temporary folder."""
    db = Database(tmp_path / "test.db")
    db.initialize()
    return db


@pytest.fixture
def transactions(database: Database) -> TransactionService:
    return TransactionService(database)


@pytest.fixture
def budgets(database: Database) -> BudgetService:
    return BudgetService(database)


@pytest.fixture
def reports(database: Database) -> ReportService:
    return ReportService(database)


@pytest.fixture
def exporter(database: Database) -> ExportService:
    return ExportService(database)

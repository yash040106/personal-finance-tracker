"""Small helpers shared by the test modules."""

from __future__ import annotations

from models.transaction import Transaction
from services.transaction_service import TransactionService


def add(
    service: TransactionService,
    transaction_type: str,
    amount: str,
    category: str,
    on: str = "2026-12-10",
    description: str | None = None,
) -> Transaction:
    """Add a transaction with a fixed date so tests never depend on 'today'."""
    return service.add_transaction(transaction_type, amount, category, description, on)

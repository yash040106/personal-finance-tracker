"""Business logic for creating, reading, updating and deleting transactions."""

from __future__ import annotations

from dataclasses import replace
from datetime import date
from decimal import Decimal

from database import Database
from exceptions import NotFoundError, ValidationError
from models.transaction import Transaction, TransactionFilter
from repositories.transaction_repository import TransactionRepository
from utils.currency import parse_rupees_to_paise
from utils.dates import timestamp_now, today
from utils.validators import (
    parse_date,
    validate_category,
    validate_description,
    validate_transaction_id,
    validate_transaction_type,
)


class TransactionService:
    """Validates input, enforces business rules and delegates storage."""

    def __init__(self, database: Database) -> None:
        self._repository = TransactionRepository(database)

    def add_transaction(
        self,
        transaction_type: str,
        amount: str | int | Decimal,
        category: str,
        description: str | None = None,
        transaction_date: str | date | None = None,
    ) -> Transaction:
        """Validate every field, then save a new income or expense record.

        When no date is given, today's local date is used.
        """
        valid_type = validate_transaction_type(transaction_type)
        transaction = Transaction(
            id=None,
            amount_paise=parse_rupees_to_paise(amount),
            type=valid_type,
            category=validate_category(category, valid_type),
            description=validate_description(description),
            transaction_date=(
                today()
                if transaction_date is None
                else parse_date(transaction_date, "date")
            ),
            created_at=timestamp_now(),
        )
        return self._repository.add(transaction)

    def get_transaction(self, transaction_id: str | int) -> Transaction:
        """Return one transaction or raise NotFoundError."""
        valid_id = validate_transaction_id(transaction_id)
        transaction = self._repository.get(valid_id)
        if transaction is None:
            raise NotFoundError(f"No transaction with ID {valid_id} was found.")
        return transaction

    def list_transactions(
        self, transaction_filter: TransactionFilter | None = None
    ) -> list[Transaction]:
        """Return matching transactions, newest first."""
        return self._repository.find(transaction_filter)

    def update_transaction(
        self,
        transaction_id: str | int,
        *,
        amount: str | int | Decimal | None = None,
        transaction_type: str | None = None,
        category: str | None = None,
        description: str | None = None,
        transaction_date: str | date | None = None,
    ) -> Transaction:
        """Change selected fields of an existing transaction.

        ``None`` means "leave unchanged"; an empty description clears it. The
        complete resulting record is validated before anything is saved, so an
        invalid change (such as switching to income while keeping the category
        Food) is rejected and the stored record stays exactly as it was.
        """
        if all(
            value is None
            for value in (
                amount,
                transaction_type,
                category,
                description,
                transaction_date,
            )
        ):
            raise ValidationError("Provide at least one field to update.")
        existing = self.get_transaction(transaction_id)
        new_type = (
            validate_transaction_type(transaction_type)
            if transaction_type is not None
            else existing.type
        )
        new_category = validate_category(
            category if category is not None else existing.category, new_type
        )
        updated = replace(
            existing,
            amount_paise=(
                parse_rupees_to_paise(amount)
                if amount is not None
                else existing.amount_paise
            ),
            type=new_type,
            category=new_category,
            description=(
                validate_description(description)
                if description is not None
                else existing.description
            ),
            transaction_date=(
                parse_date(transaction_date, "date")
                if transaction_date is not None
                else existing.transaction_date
            ),
        )
        if not self._repository.update(updated):
            raise NotFoundError(f"No transaction with ID {existing.id} was found.")
        return updated

    def delete_transaction(self, transaction_id: str | int) -> Transaction:
        """Delete a transaction and return the record that was removed."""
        existing = self.get_transaction(transaction_id)
        assert existing.id is not None
        if not self._repository.delete(existing.id):
            raise NotFoundError(f"No transaction with ID {existing.id} was found.")
        return existing

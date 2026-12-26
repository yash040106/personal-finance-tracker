"""Tests for transaction management: add, list, get, update, delete, filter."""

from __future__ import annotations

from datetime import date

import pytest

from exceptions import NotFoundError, ValidationError
from services import transaction_service
from tests.helpers import add
from utils.validators import build_transaction_filter


# --- Adding ---------------------------------------------------------------
def test_add_income(transactions):
    saved = add(
        transactions, "income", "15000", "allowance", description="Pocket money"
    )
    assert saved.id == 1
    assert saved.type == "income"
    assert saved.category == "Allowance"
    assert saved.amount_paise == 1_500_000
    assert saved.description == "Pocket money"
    assert saved.transaction_date == date(2026, 12, 10)
    assert saved.created_at  # timestamp was recorded


def test_add_expense_stores_exact_paise(transactions):
    saved = add(transactions, "expense", "150.50", "food")
    assert saved.amount_paise == 15050
    assert transactions.get_transaction(saved.id).amount_paise == 15050


def test_ids_are_unique_and_increasing(transactions):
    first = add(transactions, "expense", "10", "food")
    second = add(transactions, "expense", "10", "food")
    assert second.id == first.id + 1


def test_description_is_trimmed_and_optional(transactions):
    assert (
        add(transactions, "expense", "5", "food", description="  tea ").description
        == "tea"
    )
    assert add(transactions, "expense", "5", "food").description == ""


def test_date_defaults_to_today(transactions, monkeypatch):
    monkeypatch.setattr(transaction_service, "today", lambda: date(2026, 7, 4))
    saved = transactions.add_transaction("expense", "5", "food")
    assert saved.transaction_date == date(2026, 7, 4)


def test_type_and_category_are_case_insensitive(transactions):
    saved = transactions.add_transaction(" EXPENSE ", "5", "tRaNsPoRtAtIoN")
    assert (saved.type, saved.category) == ("expense", "Transportation")


# --- Validation: nothing is saved when input is invalid ------------------------
@pytest.mark.parametrize("amount", ["0", "-10", "abc", "10.999", "", "1e3", "1,000"])
def test_invalid_amounts_are_rejected_and_not_saved(transactions, amount):
    with pytest.raises(ValidationError):
        add(transactions, "expense", amount, "food")
    assert transactions.list_transactions() == []


@pytest.mark.parametrize(
    ("kind", "category"),
    [
        ("income", "food"),
        ("expense", "salary"),
        ("expense", "overall"),
        ("income", "unknown"),
        ("expense", ""),
    ],
)
def test_invalid_categories_are_rejected(transactions, kind, category):
    with pytest.raises(ValidationError, match="not valid for"):
        add(transactions, kind, "10", category)
    assert transactions.list_transactions() == []


def test_invalid_type_is_rejected(transactions):
    with pytest.raises(ValidationError, match="Invalid transaction type"):
        add(transactions, "refund", "10", "food")


@pytest.mark.parametrize("bad_date", ["2026-02-30", "12/10/2026", "2026-13-01", "x"])
def test_invalid_dates_are_rejected(transactions, bad_date):
    with pytest.raises(ValidationError):
        add(transactions, "expense", "10", "food", on=bad_date)
    assert transactions.list_transactions() == []


# --- Listing and retrieval ------------------------------------------------------
def test_list_is_newest_date_first_then_newest_id(transactions):
    old = add(transactions, "expense", "1", "food", on="2026-01-01")
    new_a = add(transactions, "expense", "2", "food", on="2026-12-01")
    new_b = add(transactions, "expense", "3", "food", on="2026-12-01")
    middle = add(transactions, "expense", "4", "food", on="2026-06-01")
    ids = [item.id for item in transactions.list_transactions()]
    assert ids == [new_b.id, new_a.id, middle.id, old.id]


def test_list_empty_database(transactions):
    assert transactions.list_transactions() == []


def test_get_transaction_by_id(transactions):
    saved = add(transactions, "income", "99.99", "salary")
    assert transactions.get_transaction(saved.id) == saved
    assert transactions.get_transaction(str(saved.id)) == saved


@pytest.mark.parametrize("bad_id", [999, "999"])
def test_get_unknown_id_raises_not_found(transactions, bad_id):
    with pytest.raises(NotFoundError, match="999"):
        transactions.get_transaction(bad_id)


@pytest.mark.parametrize("bad_id", ["abc", "0", "-3", "1.5", ""])
def test_malformed_ids_raise_validation_error(transactions, bad_id):
    with pytest.raises(ValidationError):
        transactions.get_transaction(bad_id)


# --- Updating -------------------------------------------------------------------
def test_update_amount_only(transactions):
    saved = add(transactions, "expense", "250", "food", description="Lunch")
    updated = transactions.update_transaction(saved.id, amount="300")
    assert updated.amount_paise == 30000
    stored = transactions.get_transaction(saved.id)
    assert stored.amount_paise == 30000
    assert stored.description == "Lunch"  # untouched fields stay the same
    assert stored.created_at == saved.created_at


def test_update_every_field(transactions):
    saved = add(transactions, "expense", "250", "food")
    transactions.update_transaction(
        saved.id,
        amount="1000.25",
        transaction_type="income",
        category="freelancing",
        description="Website project",
        transaction_date="2026-11-30",
    )
    stored = transactions.get_transaction(saved.id)
    assert (stored.type, stored.category) == ("income", "Freelancing")
    assert stored.amount_paise == 100025
    assert stored.description == "Website project"
    assert stored.transaction_date == date(2026, 11, 30)


def test_update_can_clear_description(transactions):
    saved = add(transactions, "expense", "5", "food", description="tea")
    transactions.update_transaction(saved.id, description="")
    assert transactions.get_transaction(saved.id).description == ""


def test_update_that_makes_category_incompatible_is_rejected_unchanged(transactions):
    saved = add(transactions, "expense", "250", "food")
    with pytest.raises(ValidationError, match="not valid for income"):
        transactions.update_transaction(saved.id, transaction_type="income")
    assert transactions.get_transaction(saved.id) == saved


def test_invalid_update_values_leave_record_unchanged(transactions):
    saved = add(transactions, "expense", "250", "food")
    for kwargs in (
        {"amount": "-1"},
        {"amount": "1.234"},
        {"category": "salary"},
        {"transaction_date": "2026-02-30"},
        {"transaction_type": "x"},
    ):
        with pytest.raises(ValidationError):
            transactions.update_transaction(saved.id, **kwargs)
    assert transactions.get_transaction(saved.id) == saved


def test_update_requires_at_least_one_field(transactions):
    saved = add(transactions, "expense", "250", "food")
    with pytest.raises(ValidationError, match="at least one field"):
        transactions.update_transaction(saved.id)


def test_update_unknown_id(transactions):
    with pytest.raises(NotFoundError):
        transactions.update_transaction(42, amount="10")


# --- Deleting -------------------------------------------------------------------
def test_delete_removes_the_record_and_returns_it(transactions):
    keep = add(transactions, "expense", "1", "food")
    gone = add(transactions, "expense", "2", "food")
    removed = transactions.delete_transaction(gone.id)
    assert removed == gone
    assert transactions.list_transactions() == [keep]
    with pytest.raises(NotFoundError):
        transactions.get_transaction(gone.id)


def test_delete_unknown_id_changes_nothing(transactions):
    keep = add(transactions, "expense", "1", "food")
    with pytest.raises(NotFoundError):
        transactions.delete_transaction(77)
    assert transactions.list_transactions() == [keep]


def test_deleted_ids_are_never_reused(transactions):
    first = add(transactions, "expense", "1", "food")
    transactions.delete_transaction(first.id)
    assert add(transactions, "expense", "1", "food").id == first.id + 1


# --- Filtering ------------------------------------------------------------------
@pytest.fixture
def sample(transactions):
    """A small data set spread over types, categories and dates."""
    add(transactions, "income", "20000", "salary", "2026-12-01", "December pay")
    add(transactions, "expense", "250", "food", "2026-12-03", "Lunch")
    add(transactions, "expense", "1200", "bills", "2026-12-05", "Electricity")
    add(transactions, "expense", "300", "food", "2026-11-20", "Dinner 50% off")
    add(transactions, "income", "500", "other", "2026-11-25", "Gift")
    add(transactions, "expense", "99", "other", "2025-12-15", "Old thing")
    return transactions


def _ids(service, **filters):
    found = service.list_transactions(build_transaction_filter(**filters))
    return [item.description for item in found]


def test_filter_by_type(sample):
    assert len(_ids(sample, transaction_type="income")) == 2
    assert len(_ids(sample, transaction_type="expense")) == 4


def test_filter_by_category(sample):
    assert _ids(sample, category="food") == ["Lunch", "Dinner 50% off"]


def test_filter_by_category_shared_between_types(sample):
    assert len(_ids(sample, category="other")) == 2
    assert _ids(sample, category="other", transaction_type="income") == ["Gift"]


def test_filter_by_date_range_is_inclusive(sample):
    result = _ids(sample, from_date="2026-12-01", to_date="2026-12-03")
    assert result == ["Lunch", "December pay"]


def test_filter_open_ended_ranges(sample):
    assert len(_ids(sample, from_date="2026-12-01")) == 3
    assert len(_ids(sample, to_date="2026-11-30")) == 3


def test_filter_by_month_and_year(sample):
    assert len(_ids(sample, month="12", year="2026")) == 3
    assert len(_ids(sample, month="11", year="2026")) == 2


def test_filter_by_year_only(sample):
    assert len(_ids(sample, year="2025")) == 1
    assert len(_ids(sample, year="2026")) == 5


def test_filter_combined_conditions_all_apply(sample):
    result = _ids(
        sample, transaction_type="expense", category="food", month="12", year="2026"
    )
    assert result == ["Lunch"]


def test_filter_text_search_is_case_insensitive(sample):
    assert _ids(sample, search="LUNCH") == ["Lunch"]


def test_search_treats_percent_literally(sample):
    assert _ids(sample, search="50%") == ["Dinner 50% off"]
    assert _ids(sample, search="%") == ["Dinner 50% off"]


def test_filter_with_no_matches_returns_empty_list(sample):
    assert _ids(sample, transaction_type="income", category="salary", year="2020") == []

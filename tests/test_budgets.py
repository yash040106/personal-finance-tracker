"""Tests for monthly budgets, spending calculations and status rules."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

import pytest

from exceptions import ValidationError
from models.budget import STATUS_EXCEEDED, STATUS_OK, STATUS_WARNING, Budget
from services.budget_service import BudgetService
from tests.helpers import add


def _status(budgets, category="Food", month=12, year=2026):
    found = [
        s
        for s in budgets.get_budget_statuses(month, year)
        if s.budget.category == category
    ]
    assert len(found) == 1
    return found[0]


# --- Creating and updating ----------------------------------------------------
def test_create_category_budget(budgets):
    budget, created = budgets.set_budget("3000", "food", 12, 2026)
    assert created is True
    assert budget == Budget(1, "Food", 300000, 12, 2026)


def test_create_overall_budget(budgets):
    budget, _ = budgets.set_budget("10000", "Overall", 12, 2026)
    assert budget.category == "Overall"
    assert budget.is_overall


def test_setting_again_updates_instead_of_duplicating(budgets):
    first, created_first = budgets.set_budget("3000", "food", 12, 2026)
    second, created_second = budgets.set_budget("3500.50", "FOOD", "12", "2026")
    assert (created_first, created_second) == (True, False)
    assert second.id == first.id
    assert second.amount_paise == 350050
    assert len(budgets.get_budget_statuses(12, 2026)) == 1


def test_same_category_in_different_months_are_separate_budgets(budgets):
    budgets.set_budget("100", "food", 11, 2026)
    budgets.set_budget("200", "food", 12, 2026)
    budgets.set_budget("300", "food", 12, 2027)
    assert _status(budgets, "Food", 11, 2026).budget.amount_paise == 10000
    assert _status(budgets, "Food", 12, 2026).budget.amount_paise == 20000
    assert _status(budgets, "Food", 12, 2027).budget.amount_paise == 30000


def test_budget_month_and_year_default_to_the_current_month(budgets, monkeypatch):
    monkeypatch.setattr("utils.validators.today", lambda: date(2027, 3, 9))
    budget, _ = budgets.set_budget("100", "food")
    assert (budget.month, budget.year) == (3, 2027)


@pytest.mark.parametrize("amount", ["0", "0.00", "-100", "abc", "10.555", ""])
def test_invalid_budget_amounts_are_rejected(budgets, amount):
    with pytest.raises(ValidationError):
        budgets.set_budget(amount, "food", 12, 2026)
    assert budgets.get_budget_statuses(12, 2026) == []


def test_income_category_cannot_have_a_budget(budgets):
    with pytest.raises(ValidationError, match="expenses only"):
        budgets.set_budget("100", "salary", 12, 2026)


def test_unknown_budget_category_is_rejected(budgets):
    with pytest.raises(ValidationError, match="Unknown budget category"):
        budgets.set_budget("100", "gambling", 12, 2026)


@pytest.mark.parametrize(
    ("month", "year"), [(0, 2026), (13, 2026), ("x", 2026), (1, 1800)]
)
def test_invalid_budget_period_is_rejected(budgets, month, year):
    with pytest.raises(ValidationError):
        budgets.set_budget("100", "food", month, year)


def test_other_expense_category_can_have_a_budget(budgets):
    budget, _ = budgets.set_budget("100", "other", 12, 2026)
    assert budget.category == "Other"


# --- Spending, remaining and utilization ----------------------------------------
def test_budget_with_no_expenses(budgets):
    budgets.set_budget("3000", "food", 12, 2026)
    status = _status(budgets)
    assert status.spent_paise == 0
    assert status.remaining_paise == 300000
    assert status.utilization_percent == Decimal("0.00")
    assert status.status == STATUS_OK
    assert not status.is_exceeded


def test_remaining_and_utilization_for_partial_spending(transactions, budgets):
    budgets.set_budget("3000", "food", 12, 2026)
    add(transactions, "expense", "750", "food")
    status = _status(budgets)
    assert status.spent_paise == 75000
    assert status.remaining_paise == 225000
    assert status.utilization_percent == Decimal("25.00")
    assert status.status == STATUS_OK


def test_utilization_is_truncated_to_two_decimals(transactions, budgets):
    budgets.set_budget("300", "food", 12, 2026)
    add(transactions, "expense", "200", "food")
    assert _status(budgets).utilization_percent == Decimal("66.66")  # not 66.67


@pytest.mark.parametrize(
    ("spent", "shown", "status"),
    [
        ("2399.99", "79.99", STATUS_OK),  # 79.9997% must not be displayed as 80.00%
        ("2400", "80.00", STATUS_WARNING),
        ("2999.99", "99.99", STATUS_WARNING),  # not yet 100%
        ("3000", "100.00", STATUS_WARNING),
        ("3000.01", "100.00", STATUS_EXCEEDED),  # over by one paisa: status tells
    ],
)
def test_displayed_percentage_never_reaches_a_level_early(
    transactions, budgets, spent, shown, status
):
    budgets.set_budget("3000", "food", 12, 2026)
    add(transactions, "expense", spent, "food")
    result = _status(budgets)
    assert str(result.utilization_percent) == shown
    assert result.status == status


@pytest.mark.parametrize(
    ("spent", "status", "exceeded"),
    [
        ("0", STATUS_OK, False),
        ("799.99", STATUS_OK, False),  # just below 80%
        ("800", STATUS_WARNING, False),  # exactly 80%
        ("800.01", STATUS_WARNING, False),
        ("999.99", STATUS_WARNING, False),
        ("1000", STATUS_WARNING, False),  # exactly 100%: not exceeded
        ("1000.01", STATUS_EXCEEDED, True),  # one paisa over
        ("1500", STATUS_EXCEEDED, True),
    ],
)
def test_status_thresholds_at_the_boundaries(
    transactions, budgets, spent, status, exceeded
):
    budgets.set_budget("1000", "food", 12, 2026)
    if spent != "0":
        add(transactions, "expense", spent, "food")
    result = _status(budgets)
    assert result.status == status
    assert result.is_exceeded is exceeded


def test_exactly_80_percent_utilization(transactions, budgets):
    budgets.set_budget("1000", "food", 12, 2026)
    add(transactions, "expense", "800", "food")
    result = _status(budgets)
    assert result.utilization_percent == Decimal("80.00")
    assert result.remaining_paise == 20000
    assert result.status == STATUS_WARNING


def test_exactly_100_percent_utilization(transactions, budgets):
    budgets.set_budget("1000", "food", 12, 2026)
    add(transactions, "expense", "400", "food")
    add(transactions, "expense", "600", "food")
    result = _status(budgets)
    assert result.utilization_percent == Decimal("100.00")
    assert result.remaining_paise == 0
    assert result.over_by_paise == 0
    assert not result.is_exceeded


def test_exceeded_budget_reports_negative_remaining_and_overage(transactions, budgets):
    budgets.set_budget("1000", "food", 12, 2026)
    add(transactions, "expense", "1250.50", "food")
    result = _status(budgets)
    assert result.remaining_paise == -25050
    assert result.over_by_paise == 25050
    assert result.utilization_percent == Decimal("125.05")
    assert result.is_exceeded


def test_get_exceeded_budgets_lists_only_exceeded_ones(transactions, budgets):
    budgets.set_budget("100", "food", 12, 2026)
    budgets.set_budget("100", "bills", 12, 2026)
    add(transactions, "expense", "150", "food")
    add(transactions, "expense", "50", "bills")
    exceeded = budgets.get_exceeded_budgets(12, 2026)
    assert [s.budget.category for s in exceeded] == ["Food"]


# --- Independence of overall and category budgets --------------------------------
def test_category_budget_only_counts_its_own_category(transactions, budgets):
    budgets.set_budget("1000", "food", 12, 2026)
    add(transactions, "expense", "300", "food")
    add(transactions, "expense", "5000", "shopping")
    assert _status(budgets).spent_paise == 30000


def test_overall_budget_counts_every_expense_category(transactions, budgets):
    budgets.set_budget("10000", "overall", 12, 2026)
    add(transactions, "expense", "300", "food")
    add(transactions, "expense", "5000", "shopping")
    add(transactions, "expense", "1", "other")
    assert _status(budgets, "Overall").spent_paise == 530100


def test_overall_and_category_budgets_are_calculated_independently(
    transactions, budgets
):
    budgets.set_budget("1000", "overall", 12, 2026)
    budgets.set_budget("500", "food", 12, 2026)
    add(transactions, "expense", "600", "food")  # food exceeded
    add(transactions, "expense", "100", "bills")  # overall total is 700
    overall = _status(budgets, "Overall")
    food = _status(budgets, "Food")
    assert (overall.spent_paise, overall.status) == (70000, STATUS_OK)
    assert (food.spent_paise, food.status) == (60000, STATUS_EXCEEDED)


def test_overall_budget_can_be_exceeded_while_every_category_is_fine(
    transactions, budgets
):
    budgets.set_budget("1000", "overall", 12, 2026)
    budgets.set_budget("900", "food", 12, 2026)
    budgets.set_budget("900", "bills", 12, 2026)
    add(transactions, "expense", "600", "food")
    add(transactions, "expense", "600", "bills")
    assert _status(budgets, "Overall").is_exceeded
    assert not _status(budgets, "Food").is_exceeded
    assert not _status(budgets, "Bills").is_exceeded


def test_income_is_never_counted_as_spending(transactions, budgets):
    budgets.set_budget("1000", "overall", 12, 2026)
    budgets.set_budget("1000", "other", 12, 2026)
    add(transactions, "income", "50000", "other")  # "Other" exists for income too
    add(transactions, "income", "50000", "salary")
    assert _status(budgets, "Overall").spent_paise == 0
    assert _status(budgets, "Other").spent_paise == 0


def test_only_the_budgets_month_is_counted(transactions, budgets):
    budgets.set_budget("1000", "food", 12, 2026)
    add(transactions, "expense", "100", "food", "2026-12-01")
    add(transactions, "expense", "100", "food", "2026-12-31")
    add(transactions, "expense", "900", "food", "2026-11-30")
    add(transactions, "expense", "900", "food", "2027-01-01")
    add(transactions, "expense", "900", "food", "2025-12-15")
    assert _status(budgets).spent_paise == 20000


def test_editing_or_deleting_transactions_updates_budget_status(transactions, budgets):
    budgets.set_budget("1000", "food", 12, 2026)
    big = add(transactions, "expense", "1200", "food")
    assert _status(budgets).is_exceeded
    transactions.update_transaction(big.id, amount="900")
    assert not _status(budgets).is_exceeded
    transactions.update_transaction(big.id, category="bills")
    assert _status(budgets).spent_paise == 0
    transactions.delete_transaction(big.id)
    assert _status(budgets, "Food").spent_paise == 0


def test_budgets_list_overall_first_then_alphabetical(budgets):
    for category in ("transportation", "food", "overall", "bills"):
        budgets.set_budget("100", category, 12, 2026)
    names = [s.budget.category for s in budgets.get_budget_statuses(12, 2026)]
    assert names == ["Overall", "Bills", "Food", "Transportation"]


def test_no_budgets_returns_empty_list(budgets):
    assert budgets.get_budget_statuses(12, 2026) == []


def test_evaluate_is_a_pure_function():
    budget = Budget(1, "Food", 10000, 12, 2026)
    result = BudgetService.evaluate(budget, 8000)
    assert result.status == STATUS_WARNING
    assert result.remaining_paise == 2000


def test_repository_lookup_by_key(database, budgets):
    from repositories.budget_repository import BudgetRepository

    repository = BudgetRepository(database)
    assert repository.get("Food", 12, 2026) is None
    budgets.set_budget("100", "food", 12, 2026)
    found = repository.get("Food", 12, 2026)
    assert found is not None and found.amount_paise == 10000
    assert repository.get("Food", 11, 2026) is None

"""Tests for financial summaries and reports."""

from __future__ import annotations

from decimal import Decimal

import pytest

from exceptions import ValidationError
from tests.helpers import add


def test_prd_example_income_20000_expenses_7500(transactions, reports):
    add(transactions, "income", "20000", "salary")
    add(transactions, "expense", "4500", "bills")
    add(transactions, "expense", "3000", "food")
    summary = reports.financial_summary(12, 2026)
    assert summary.total_income_paise == 2_000_000
    assert summary.total_expenses_paise == 750_000
    assert summary.net_cash_flow_paise == 1_250_000
    assert summary.transaction_count == 3


def test_summary_of_empty_database_is_all_zero_not_an_error(reports):
    summary = reports.financial_summary()
    assert summary.period_label == "All time"
    assert summary.total_income_paise == 0
    assert summary.total_expenses_paise == 0
    assert summary.net_cash_flow_paise == 0
    assert summary.transaction_count == 0
    assert summary.highest_expense is None
    assert summary.average_expense_paise is None  # N/A, no division by zero


def test_summary_with_only_income_has_no_average_or_highest(transactions, reports):
    add(transactions, "income", "100", "salary")
    summary = reports.financial_summary()
    assert summary.average_expense_paise is None
    assert summary.highest_expense is None
    assert summary.net_cash_flow_paise == 10000


def test_net_cash_flow_can_be_negative(transactions, reports):
    add(transactions, "income", "100", "salary")
    add(transactions, "expense", "350.25", "food")
    assert reports.financial_summary().net_cash_flow_paise == -25025


def test_average_expense_ignores_income_and_counts_only_expenses(transactions, reports):
    add(transactions, "income", "9999", "salary")
    add(transactions, "expense", "100", "food")
    add(transactions, "expense", "200", "food")
    add(transactions, "expense", "300", "food")
    summary = reports.financial_summary()
    assert summary.expense_count == 3
    assert summary.average_expense_paise == 20000
    assert summary.transaction_count == 4


@pytest.mark.parametrize(
    ("amounts", "expected_paise"),
    [
        (["0.01", "0.02"], 2),  # 1.5 paise rounds half up to 2
        (["100.00", "100.01", "100.01"], 10001),  # 100.0066... -> 100.01
        (["0.01", "0.01", "0.02"], 1),  # 1.33 -> 1
        (["10.00", "10.01"], 1001),  # 1000.5 paise -> 1001
    ],
)
def test_average_expense_rounds_half_up_to_the_paisa(
    transactions, reports, amounts, expected_paise
):
    for amount in amounts:
        add(transactions, "expense", amount, "food")
    assert reports.financial_summary().average_expense_paise == expected_paise


def test_highest_expense_is_the_largest_expense_not_income(transactions, reports):
    add(transactions, "income", "50000", "salary")
    add(transactions, "expense", "250", "food")
    big = add(transactions, "expense", "1200", "bills", description="Rent")
    add(transactions, "expense", "999.99", "shopping")
    highest = reports.financial_summary().highest_expense
    assert highest.id == big.id
    assert highest.amount_paise == 120000


def test_highest_expense_tie_prefers_most_recent(transactions, reports):
    add(transactions, "expense", "500", "food", on="2026-12-01")
    later = add(transactions, "expense", "500", "bills", on="2026-12-09")
    assert reports.financial_summary().highest_expense.id == later.id


def test_monthly_summary_uses_transaction_date_and_excludes_other_months(
    transactions, reports
):
    add(transactions, "income", "1000", "salary", "2026-12-01")
    add(transactions, "expense", "100", "food", "2026-12-31")
    add(transactions, "expense", "700", "food", "2026-11-30")
    add(transactions, "expense", "800", "food", "2027-01-01")
    add(transactions, "expense", "900", "food", "2025-12-15")
    december = reports.financial_summary(12, 2026)
    assert december.period_label == "December 2026"
    assert december.total_income_paise == 100000
    assert december.total_expenses_paise == 10000
    assert december.transaction_count == 2
    assert reports.financial_summary(11, 2026).total_expenses_paise == 70000


def test_leap_day_belongs_to_february(transactions, reports):
    add(transactions, "expense", "10", "food", "2028-02-29")
    add(transactions, "expense", "20", "food", "2028-03-01")
    assert reports.financial_summary(2, 2028).total_expenses_paise == 1000


def test_yearly_summary(transactions, reports):
    add(transactions, "expense", "10", "food", "2026-01-01")
    add(transactions, "expense", "20", "food", "2026-12-31")
    add(transactions, "expense", "40", "food", "2027-01-01")
    summary = reports.financial_summary(year=2026)
    assert summary.period_label == "Year 2026"
    assert summary.total_expenses_paise == 3000


def test_summary_rejects_invalid_month_or_year(reports):
    with pytest.raises(ValidationError):
        reports.financial_summary(13, 2026)
    with pytest.raises(ValidationError):
        reports.financial_summary(1, "abc")


def test_summary_reflects_updates_and_deletes_immediately(transactions, reports):
    kept = add(transactions, "expense", "100", "food")
    removed = add(transactions, "expense", "50", "food")
    assert reports.financial_summary(12, 2026).total_expenses_paise == 15000
    transactions.update_transaction(kept.id, amount="120")
    transactions.delete_transaction(removed.id)
    assert reports.financial_summary(12, 2026).total_expenses_paise == 12000


def test_large_totals_stay_exact(transactions, reports):
    for _ in range(3):
        add(transactions, "expense", "999999999.99", "shopping")
    assert reports.financial_summary().total_expenses_paise == 299_999_999_997


# --- Category, comparison and top reports -----------------------------------------
@pytest.fixture
def december(transactions):
    add(transactions, "income", "20000", "salary")
    add(transactions, "expense", "3000", "food")
    add(transactions, "expense", "1000", "food")
    add(transactions, "expense", "2000", "bills")
    add(transactions, "expense", "500", "shopping")
    add(transactions, "expense", "500", "education")
    add(transactions, "expense", "9999", "food", on="2026-11-10")
    return transactions


def test_category_report_totals_counts_and_order(december, reports):
    rows = reports.category_expense_report(12, 2026)
    assert [(r.category, r.total_paise, r.transaction_count) for r in rows] == [
        ("Food", 400000, 2),
        ("Bills", 200000, 1),
        ("Education", 50000, 1),  # ties are broken alphabetically
        ("Shopping", 50000, 1),
    ]


def test_category_shares_are_percentages_of_total_expenses(december, reports):
    shares = {
        r.category: r.share_percent for r in reports.category_expense_report(12, 2026)
    }
    assert shares["Food"] == Decimal("57.14")
    assert shares["Bills"] == Decimal("28.57")
    assert shares["Shopping"] == Decimal("7.14")


def test_category_report_ignores_income_and_other_months(december, reports):
    assert "Salary" not in [
        r.category for r in reports.category_expense_report(12, 2026)
    ]
    assert reports.category_expense_report(1, 2030) == []


def test_top_spending_categories(december, reports):
    top = reports.top_spending_categories(12, 2026, limit=2)
    assert [r.category for r in top] == ["Food", "Bills"]
    assert len(reports.top_spending_categories(12, 2026)) == 3  # default is 3
    with pytest.raises(ValidationError):
        reports.top_spending_categories(12, 2026, limit=0)


def test_income_vs_expense_surplus(december, reports):
    result = reports.income_vs_expense(12, 2026)
    assert result.total_income_paise == 2_000_000
    assert result.total_expenses_paise == 700_000
    assert result.difference_paise == 1_300_000
    assert result.expense_ratio_percent == Decimal("35.00")
    assert result.verdict == "surplus"


def test_income_vs_expense_deficit(transactions, reports):
    add(transactions, "income", "100", "salary")
    add(transactions, "expense", "150", "food")
    result = reports.income_vs_expense(12, 2026)
    assert result.verdict == "deficit"
    assert result.difference_paise == -5000
    assert result.expense_ratio_percent == Decimal("150.00")


def test_income_vs_expense_break_even(transactions, reports):
    add(transactions, "income", "100", "salary")
    add(transactions, "expense", "100", "food")
    assert reports.income_vs_expense(12, 2026).verdict == "break-even"


def test_income_vs_expense_without_income_has_no_ratio(transactions, reports):
    add(transactions, "expense", "100", "food")
    result = reports.income_vs_expense(12, 2026)
    assert result.expense_ratio_percent is None
    assert result.verdict == "deficit"


def test_income_vs_expense_for_empty_month(reports):
    result = reports.income_vs_expense(1, 2030)
    assert (result.total_income_paise, result.total_expenses_paise) == (0, 0)
    assert result.expense_ratio_percent is None
    assert result.verdict == "break-even"


def test_monthly_report_bundles_every_section(december, budgets, reports):
    budgets.set_budget("5000", "food", 12, 2026)
    budgets.set_budget("6000", "overall", 12, 2026)
    report = reports.monthly_report(12, 2026, top=2)
    assert report.summary.total_expenses_paise == 700000
    assert len(report.categories) == 4
    assert len(report.top_categories) == 2
    assert report.comparison.verdict == "surplus"
    assert [b.budget.category for b in report.budgets] == ["Overall", "Food"]
    assert [b.is_exceeded for b in report.budgets] == [True, False]


def test_monthly_report_for_empty_month(reports):
    report = reports.monthly_report(1, 2030)
    assert report.summary.transaction_count == 0
    assert report.categories == []
    assert report.budgets == []

"""Financial summaries and reports built from stored transactions."""

from __future__ import annotations

from config import DEFAULT_TOP_CATEGORIES
from database import Database
from exceptions import ValidationError
from models.budget import BudgetStatus
from models.summary import (
    CategoryTotal,
    FinancialSummary,
    IncomeExpenseComparison,
    MonthlyReport,
)
from models.transaction import TransactionFilter
from repositories.transaction_repository import TransactionRepository
from services.budget_service import BudgetService
from utils.currency import percentage, round_half_up_div
from utils.dates import Period, month_bounds
from utils.validators import resolve_month_year, validate_month, validate_year


class ReportService:
    """Calculates summaries and the five report types required by the PRD."""

    def __init__(
        self, database: Database, budget_service: BudgetService | None = None
    ) -> None:
        self._transactions = TransactionRepository(database)
        self._budget_service = budget_service or BudgetService(database)

    @staticmethod
    def _check_limit(limit: int) -> None:
        """Reject a non-positive number of top categories."""
        if limit < 1:
            raise ValidationError("The number of top categories must be at least 1.")

    def financial_summary(
        self, month: str | int | None = None, year: str | int | None = None
    ) -> FinancialSummary:
        """Summarize all time, a whole year, or one month (FR-03).

        The average expense is total expenses divided by the number of expense
        transactions, rounded half-up to the nearest paisa; it is ``None``
        (shown as N/A) when there are no expenses.
        """
        period = Period.from_selection(
            validate_month(month) if month is not None else None,
            validate_year(year) if year is not None else None,
        )
        period_filter = TransactionFilter(start_date=period.start, end_date=period.end)
        totals = self._transactions.totals(period_filter)
        average = (
            round_half_up_div(totals.total_expenses_paise, totals.expense_count)
            if totals.expense_count
            else None
        )
        return FinancialSummary(
            period_label=period.label,
            total_income_paise=totals.total_income_paise,
            total_expenses_paise=totals.total_expenses_paise,
            transaction_count=totals.transaction_count,
            expense_count=totals.expense_count,
            highest_expense=self._transactions.highest_expense(period_filter),
            average_expense_paise=average,
        )

    def category_expense_report(
        self, month: str | int | None = None, year: str | int | None = None
    ) -> list[CategoryTotal]:
        """Expense totals per category for a month, biggest first."""
        valid_month, valid_year = resolve_month_year(month, year)
        start, end = month_bounds(valid_year, valid_month)
        rows = self._transactions.expense_totals_by_category(
            TransactionFilter(start_date=start, end_date=end)
        )
        grand_total = sum(total for _, total, _ in rows)
        return [
            CategoryTotal(category, total, count, percentage(total, grand_total))
            for category, total, count in rows
        ]

    def top_spending_categories(
        self,
        month: str | int | None = None,
        year: str | int | None = None,
        limit: int = DEFAULT_TOP_CATEGORIES,
    ) -> list[CategoryTotal]:
        """The ``limit`` categories with the highest spending in a month."""
        self._check_limit(limit)
        return self.category_expense_report(month, year)[:limit]

    def income_vs_expense(
        self, month: str | int | None = None, year: str | int | None = None
    ) -> IncomeExpenseComparison:
        """Compare income with expenses for a month."""
        valid_month, valid_year = resolve_month_year(month, year)
        summary = self.financial_summary(valid_month, valid_year)
        income = summary.total_income_paise
        expenses = summary.total_expenses_paise
        difference = income - expenses
        ratio = percentage(expenses, income) if income > 0 else None
        if difference > 0:
            verdict = "surplus"
        elif difference < 0:
            verdict = "deficit"
        else:
            verdict = "break-even"
        return IncomeExpenseComparison(income, expenses, difference, ratio, verdict)

    def budget_report(
        self, month: str | int | None = None, year: str | int | None = None
    ) -> list[BudgetStatus]:
        """Budget utilization for every budget set for the month."""
        return self._budget_service.get_budget_statuses(month, year)

    def monthly_report(
        self,
        month: str | int | None = None,
        year: str | int | None = None,
        top: int = DEFAULT_TOP_CATEGORIES,
    ) -> MonthlyReport:
        """Bundle every report section for one month."""
        valid_month, valid_year = resolve_month_year(month, year)
        self._check_limit(top)
        categories = self.category_expense_report(valid_month, valid_year)
        return MonthlyReport(
            month=valid_month,
            year=valid_year,
            summary=self.financial_summary(valid_month, valid_year),
            categories=categories,
            comparison=self.income_vs_expense(valid_month, valid_year),
            top_categories=categories[:top],
            budgets=self.budget_report(valid_month, valid_year),
        )

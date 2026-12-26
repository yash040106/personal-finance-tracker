"""Result objects produced by summaries and reports."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

from models.budget import BudgetStatus
from models.transaction import Transaction


@dataclass(frozen=True)
class PeriodTotals:
    """Raw integer totals (in paise) returned by the database for a period."""

    total_income_paise: int
    total_expenses_paise: int
    transaction_count: int
    expense_count: int


@dataclass(frozen=True)
class FinancialSummary:
    """Totals and spending metrics for all time, a year or a month."""

    period_label: str
    total_income_paise: int
    total_expenses_paise: int
    transaction_count: int
    expense_count: int
    highest_expense: Transaction | None
    average_expense_paise: int | None

    @property
    def net_cash_flow_paise(self) -> int:
        """Income minus expenses. Not a bank balance (see PRD FR-03)."""
        return self.total_income_paise - self.total_expenses_paise


@dataclass(frozen=True)
class CategoryTotal:
    """Spending in one expense category and its share of all expenses."""

    category: str
    total_paise: int
    transaction_count: int
    share_percent: Decimal


@dataclass(frozen=True)
class IncomeExpenseComparison:
    """Income versus expenses for a month.

    ``expense_ratio_percent`` is ``None`` when there is no income, because a
    percentage of zero income would require dividing by zero.
    """

    total_income_paise: int
    total_expenses_paise: int
    difference_paise: int
    expense_ratio_percent: Decimal | None
    verdict: str  # "surplus", "deficit" or "break-even"


@dataclass(frozen=True)
class MonthlyReport:
    """Everything shown by the ``report`` command for one month."""

    month: int
    year: int
    summary: FinancialSummary
    categories: list[CategoryTotal]
    comparison: IncomeExpenseComparison
    top_categories: list[CategoryTotal]
    budgets: list[BudgetStatus]

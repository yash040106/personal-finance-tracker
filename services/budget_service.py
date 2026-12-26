"""Business logic for monthly budgets (overall and per category)."""

from __future__ import annotations

from decimal import Decimal

from config import (
    BUDGET_WARNING_PERCENT,
    EXPENSE_CATEGORIES,
    INCOME_CATEGORIES,
    OVERALL_BUDGET_CATEGORY,
)
from database import Database
from exceptions import ValidationError
from models.budget import (
    STATUS_EXCEEDED,
    STATUS_OK,
    STATUS_WARNING,
    Budget,
    BudgetStatus,
)
from models.transaction import TransactionFilter
from repositories.budget_repository import BudgetRepository
from repositories.transaction_repository import TransactionRepository
from utils.currency import parse_rupees_to_paise, percentage
from utils.dates import month_bounds
from utils.validators import resolve_month_year


class BudgetService:
    """Sets budgets and measures spending against them."""

    def __init__(self, database: Database) -> None:
        self._budgets = BudgetRepository(database)
        self._transactions = TransactionRepository(database)

    @staticmethod
    def validate_budget_category(category: str) -> str:
        """Return ``Overall`` or a canonical expense category (BR-08).

        Income categories are rejected because budgets apply to expenses only.
        """
        wanted = str(category).strip().lower()
        if wanted == OVERALL_BUDGET_CATEGORY.lower():
            return OVERALL_BUDGET_CATEGORY
        for name in EXPENSE_CATEGORIES:
            if name.lower() == wanted:
                return name
        if wanted in {name.lower() for name in INCOME_CATEGORIES}:
            raise ValidationError(
                f"'{category}' is an income category. Budgets apply to expenses only."
            )
        raise ValidationError(
            f"Unknown budget category '{category}'. Use 'Overall' or one of: "
            f"{', '.join(EXPENSE_CATEGORIES)}."
        )

    def set_budget(
        self,
        amount: str | int | Decimal,
        category: str,
        month: str | int | None = None,
        year: str | int | None = None,
    ) -> tuple[Budget, bool]:
        """Create a budget, or update the existing one for the same key.

        Month and year default to the current month. Returns ``(budget,
        created)``; ``created`` is False when an existing budget was updated.
        """
        valid_category = self.validate_budget_category(category)
        amount_paise = parse_rupees_to_paise(amount)  # rejects zero and negatives
        valid_month, valid_year = resolve_month_year(month, year)
        return self._budgets.upsert(
            valid_category, amount_paise, valid_month, valid_year
        )

    @staticmethod
    def evaluate(budget: Budget, spent_paise: int) -> BudgetStatus:
        """Compute remaining amount, utilization and status for one budget.

        * exceeded  - spending is strictly greater than the budget
        * warning   - spending has reached 80% but is not above 100%
        * ok        - spending is below 80%

        The comparisons use integer arithmetic, so exactly 80% and exactly
        100% are classified precisely, with no rounding surprises.

        The displayed utilization is *truncated* to two decimals (not rounded),
        so "80.00%" or "100.00%" is only shown when that level is really reached.
        """
        remaining = budget.amount_paise - spent_paise
        utilization: Decimal = percentage(
            spent_paise, budget.amount_paise, round_down=True
        )
        if spent_paise > budget.amount_paise:
            status = STATUS_EXCEEDED
        elif spent_paise * 100 >= budget.amount_paise * BUDGET_WARNING_PERCENT:
            status = STATUS_WARNING
        else:
            status = STATUS_OK
        return BudgetStatus(budget, spent_paise, remaining, utilization, status)

    def get_budget_statuses(
        self, month: str | int | None = None, year: str | int | None = None
    ) -> list[BudgetStatus]:
        """Return every budget of a month with its spending and status.

        The overall budget is compared with all expenses of the month; a
        category budget only with expenses in that category. Income is never
        counted, and the two kinds are calculated independently.
        """
        valid_month, valid_year = resolve_month_year(month, year)
        start, end = month_bounds(valid_year, valid_month)
        statuses: list[BudgetStatus] = []
        for budget in self._budgets.list_for_month(valid_month, valid_year):
            spending_filter = TransactionFilter(
                category=None if budget.is_overall else budget.category,
                start_date=start,
                end_date=end,
            )
            spent = self._transactions.sum_expenses(spending_filter)
            statuses.append(self.evaluate(budget, spent))
        return statuses

    def get_exceeded_budgets(
        self, month: str | int | None = None, year: str | int | None = None
    ) -> list[BudgetStatus]:
        """Return only the budgets whose spending is above the limit."""
        return [s for s in self.get_budget_statuses(month, year) if s.is_exceeded]

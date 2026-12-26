"""Budget domain models."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

from config import OVERALL_BUDGET_CATEGORY

STATUS_OK = "ok"
STATUS_WARNING = "warning"
STATUS_EXCEEDED = "exceeded"


@dataclass(frozen=True)
class Budget:
    """A monthly spending limit for one expense category, or for everything."""

    id: int | None
    category: str
    amount_paise: int
    month: int
    year: int

    @property
    def is_overall(self) -> bool:
        """True for the overall monthly budget (reserved category name)."""
        return self.category == OVERALL_BUDGET_CATEGORY


@dataclass(frozen=True)
class BudgetStatus:
    """A budget together with what has been spent against it.

    ``remaining_paise`` is negative when the budget has been exceeded.
    ``utilization_percent`` is a two-decimal Decimal such as ``Decimal("80.00")``.
    """

    budget: Budget
    spent_paise: int
    remaining_paise: int
    utilization_percent: Decimal
    status: str

    @property
    def is_exceeded(self) -> bool:
        """True only when spending is strictly above the budget amount."""
        return self.status == STATUS_EXCEEDED

    @property
    def over_by_paise(self) -> int:
        """How far over budget the spending is (zero when not exceeded)."""
        return max(0, -self.remaining_paise)

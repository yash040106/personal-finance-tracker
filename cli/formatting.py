"""Turn model objects into clean, plain-ASCII terminal text.

Nothing here talks to the database or applies business rules; these functions
only decide how results look.
"""

from __future__ import annotations

import textwrap
from collections.abc import Collection, Sequence

from models.budget import STATUS_EXCEEDED, STATUS_OK, STATUS_WARNING, BudgetStatus
from models.summary import (
    CategoryTotal,
    FinancialSummary,
    IncomeExpenseComparison,
)
from models.transaction import Transaction
from utils.currency import format_paise

_MAX_DESCRIPTION_WIDTH = 40
_STATUS_TEXT = {
    STATUS_OK: "OK",
    STATUS_WARNING: "WARNING",
    STATUS_EXCEEDED: "EXCEEDED",
}
_NOTE_WIDTH = 78


def render_table(
    headers: Sequence[str],
    rows: Sequence[Sequence[str]],
    right_aligned: Collection[int] = (),
) -> str:
    """Render aligned columns with a dashed line under the header."""
    widths = [len(header) for header in headers]
    for row in rows:
        for index, cell in enumerate(row):
            widths[index] = max(widths[index], len(cell))

    def render_row(cells: Sequence[str]) -> str:
        parts = [
            cell.rjust(widths[i]) if i in right_aligned else cell.ljust(widths[i])
            for i, cell in enumerate(cells)
        ]
        return "  ".join(parts).rstrip()

    lines = [render_row(headers), "  ".join("-" * width for width in widths)]
    lines.extend(render_row(row) for row in rows)
    return "\n".join(lines)


def format_heading(title: str) -> str:
    """A title underlined with equals signs."""
    return f"{title}\n{'=' * len(title)}"


def format_subheading(title: str) -> str:
    """A title underlined with dashes (used for report sections)."""
    return f"{title}\n{'-' * len(title)}"


def truncate(text: str, width: int) -> str:
    """Shorten long text with '...' so table rows stay readable."""
    return text if len(text) <= width else text[: width - 3] + "..."


def describe_transaction(transaction: Transaction) -> str:
    """One-line description used in confirmations, e.g. for deletion."""
    text = (
        f"#{transaction.id}  {transaction.transaction_date.isoformat()}  "
        f"{transaction.type}  {transaction.category}  "
        f"{format_paise(transaction.amount_paise)}"
    )
    if transaction.description:
        text += f"  ({transaction.description})"
    return text


def format_transaction_table(transactions: Sequence[Transaction]) -> str:
    """Table of transactions plus a count line."""
    rows = [
        [
            str(item.id),
            item.transaction_date.isoformat(),
            item.type,
            item.category,
            format_paise(item.amount_paise),
            truncate(item.description, _MAX_DESCRIPTION_WIDTH),
        ]
        for item in transactions
    ]
    table = render_table(
        ["ID", "Date", "Type", "Category", "Amount", "Description"],
        rows,
        right_aligned={0, 4},
    )
    return f"{table}\n\n{len(transactions)} transaction(s) shown."


def format_summary(summary: FinancialSummary) -> str:
    """Multi-line financial summary for a period."""
    highest = summary.highest_expense
    highest_text = (
        f"{format_paise(highest.amount_paise)} "
        f"({highest.category} on {highest.transaction_date.isoformat()})"
        if highest
        else "N/A"
    )
    average_text = (
        format_paise(summary.average_expense_paise)
        if summary.average_expense_paise is not None
        else "N/A"
    )
    lines = [
        format_heading(f"Financial Summary - {summary.period_label}"),
        f"Total income     : {format_paise(summary.total_income_paise)}",
        f"Total expenses   : {format_paise(summary.total_expenses_paise)}",
        f"Net cash flow    : {format_paise(summary.net_cash_flow_paise)}",
        f"Transactions     : {summary.transaction_count}",
        f"Highest expense  : {highest_text}",
        f"Average expense  : {average_text}",
        "",
        textwrap.fill(
            "Note: net cash flow is income minus expenses for this period only. "
            "It is not your bank balance.",
            width=_NOTE_WIDTH,
        ),
    ]
    if summary.transaction_count == 0:
        lines.insert(1, "No transactions recorded for this period.")
    return "\n".join(lines)


def format_category_table(categories: Sequence[CategoryTotal]) -> str:
    """Table of expense totals per category."""
    rows = [
        [
            item.category,
            format_paise(item.total_paise),
            f"{item.share_percent}%",
            str(item.transaction_count),
        ]
        for item in categories
    ]
    return render_table(
        ["Category", "Total", "Share", "Count"], rows, right_aligned={1, 2, 3}
    )


def format_comparison(comparison: IncomeExpenseComparison) -> str:
    """Income-versus-expense lines."""
    if comparison.expense_ratio_percent is None:
        ratio_text = "No income recorded, so no ratio can be calculated."
    else:
        ratio_text = f"Expenses are {comparison.expense_ratio_percent}% of income."
    return "\n".join(
        [
            f"Income      : {format_paise(comparison.total_income_paise)}",
            f"Expenses    : {format_paise(comparison.total_expenses_paise)}",
            f"Difference  : {format_paise(comparison.difference_paise)} "
            f"({comparison.verdict})",
            ratio_text,
        ]
    )


def format_budget_table(statuses: Sequence[BudgetStatus]) -> str:
    """Table of budgets with spending, remaining amount, utilization, status."""
    rows = [
        [
            item.budget.category,
            format_paise(item.budget.amount_paise),
            format_paise(item.spent_paise),
            format_paise(item.remaining_paise),
            f"{item.utilization_percent}%",
            _STATUS_TEXT[item.status],
        ]
        for item in statuses
    ]
    return render_table(
        ["Category", "Budget", "Spent", "Remaining", "Used", "Status"],
        rows,
        right_aligned={1, 2, 3, 4},
    )


def format_exceeded_budgets(statuses: Sequence[BudgetStatus]) -> str:
    """Sentence-style list of exceeded budgets for the report."""
    exceeded = [item for item in statuses if item.is_exceeded]
    if not exceeded:
        return "No budgets have been exceeded."
    lines = [f"{len(exceeded)} budget(s) exceeded:"]
    lines.extend(
        f"  - {item.budget.category}: over by {format_paise(item.over_by_paise)}"
        for item in exceeded
    )
    return "\n".join(lines)

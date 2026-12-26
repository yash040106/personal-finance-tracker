"""Command handlers: call services and print results.

Each handler receives the parsed arguments and a ``Services`` bundle and
returns a process exit code. Expected failures are raised as
FinanceTrackerError subclasses and reported by main.py.
"""

from __future__ import annotations

import argparse
from collections.abc import Callable
from dataclasses import dataclass

from cli import formatting
from config import EXIT_OK, OVERALL_BUDGET_CATEGORY
from database import Database
from services.budget_service import BudgetService
from services.export_service import ExportService
from services.report_service import ReportService
from services.transaction_service import TransactionService
from utils.currency import format_paise
from utils.dates import month_label
from utils.validators import build_transaction_filter

COMMAND_PREFIX = "python main.py"


@dataclass(frozen=True)
class Services:
    """The service objects shared by all command handlers."""

    database: Database
    transactions: TransactionService
    budgets: BudgetService
    reports: ReportService
    exporter: ExportService


def build_services(database: Database) -> Services:
    """Create every service around one database."""
    budgets = BudgetService(database)
    return Services(
        database=database,
        transactions=TransactionService(database),
        budgets=budgets,
        reports=ReportService(database, budgets),
        exporter=ExportService(database),
    )


def confirm(prompt: str) -> bool:
    """Ask a yes/no question; anything except y/yes (or no input) means no."""
    try:
        answer = input(prompt)
    except EOFError:
        return False
    return answer.strip().lower() in {"y", "yes"}


def _filter_from_args(args: argparse.Namespace):
    return build_transaction_filter(
        transaction_type=args.transaction_type,
        category=args.category,
        from_date=args.from_date,
        to_date=args.to_date,
        month=args.month,
        year=args.year,
        search=args.search,
    )


def handle_init(args: argparse.Namespace, services: Services) -> int:
    print(f"Database ready at: {services.database.path}")
    return EXIT_OK


def handle_add(args: argparse.Namespace, services: Services) -> int:
    transaction = services.transactions.add_transaction(
        args.transaction_type,
        args.amount,
        args.category,
        args.description,
        args.date,
    )
    print(
        f"Added {transaction.type} #{transaction.id}: "
        f"{format_paise(transaction.amount_paise)} in {transaction.category} "
        f"on {transaction.transaction_date.isoformat()}."
    )
    return EXIT_OK


def _has_filters(args: argparse.Namespace) -> bool:
    """True if the user supplied at least one filter option."""
    options = (
        args.transaction_type,
        args.category,
        args.from_date,
        args.to_date,
        args.month,
        args.year,
        args.search,
    )
    return any(value is not None for value in options)


def handle_list(args: argparse.Namespace, services: Services) -> int:
    transactions = services.transactions.list_transactions(_filter_from_args(args))
    if transactions:
        print(formatting.format_transaction_table(transactions))
    elif _has_filters(args):
        print("No transactions match your filters.")
    else:
        print(f"No transactions yet. Add one with: {COMMAND_PREFIX} add --help")
    return EXIT_OK


def handle_update(args: argparse.Namespace, services: Services) -> int:
    updated = services.transactions.update_transaction(
        args.id,
        amount=args.amount,
        transaction_type=args.transaction_type,
        category=args.category,
        description=args.description,
        transaction_date=args.date,
    )
    print(f"Updated transaction {formatting.describe_transaction(updated)}")
    return EXIT_OK


def handle_delete(args: argparse.Namespace, services: Services) -> int:
    transaction = services.transactions.get_transaction(args.id)
    print(f"Transaction to delete: {formatting.describe_transaction(transaction)}")
    if not args.yes and not confirm("Delete this transaction permanently? [y/N]: "):
        print("Deletion cancelled. The transaction was not changed.")
        return EXIT_OK
    services.transactions.delete_transaction(args.id)
    print(f"Deleted transaction #{transaction.id}.")
    return EXIT_OK


def handle_summary(args: argparse.Namespace, services: Services) -> int:
    summary = services.reports.financial_summary(args.month, args.year)
    print(formatting.format_summary(summary))
    return EXIT_OK


def _handle_budget_set(args: argparse.Namespace, services: Services) -> int:
    category = OVERALL_BUDGET_CATEGORY if args.overall else args.category
    budget, created = services.budgets.set_budget(
        args.amount, category, args.month, args.year
    )
    verb = "Created" if created else "Updated"
    period = month_label(budget.year, budget.month)
    print(
        f"{verb} {budget.category} budget for {period}: "
        f"{format_paise(budget.amount_paise)}."
    )
    return EXIT_OK


def _handle_budget_show(args: argparse.Namespace, services: Services) -> int:
    statuses = services.budgets.get_budget_statuses(args.month, args.year)
    if not statuses:
        print(
            "No budgets are set for this month. Set one with: "
            f"{COMMAND_PREFIX} budget set --category food --amount 3000"
        )
        return EXIT_OK
    first = statuses[0].budget
    print(
        formatting.format_heading(f"Budgets - {month_label(first.year, first.month)}")
    )
    print(formatting.format_budget_table(statuses))
    print()
    print(formatting.format_exceeded_budgets(statuses))
    return EXIT_OK


def handle_budget(args: argparse.Namespace, services: Services) -> int:
    if args.budget_command == "set":
        return _handle_budget_set(args, services)
    return _handle_budget_show(args, services)


def handle_report(args: argparse.Namespace, services: Services) -> int:
    report = services.reports.monthly_report(args.month, args.year, args.top)
    wanted = args.section
    blocks = [
        formatting.format_heading(
            f"Monthly Report - {month_label(report.year, report.month)}"
        )
    ]
    if report.summary.transaction_count == 0:
        blocks.append("No transactions recorded for this month.")
    if wanted in ("all", "summary"):
        blocks.append(formatting.format_summary(report.summary))
    if wanted in ("all", "categories"):
        blocks.append(
            _section("Expenses by category", _category_text(report.categories))
        )
    if wanted in ("all", "comparison"):
        blocks.append(
            _section(
                "Income vs expenses", formatting.format_comparison(report.comparison)
            )
        )
    if wanted in ("all", "top"):
        blocks.append(
            _section(
                f"Top {args.top} spending categories",
                _category_text(report.top_categories),
            )
        )
    if wanted in ("all", "budgets"):
        blocks.append(_section("Budget utilization", _budget_text(report.budgets)))
    print("\n\n".join(blocks))
    return EXIT_OK


def _section(title: str, body: str) -> str:
    return f"{formatting.format_subheading(title)}\n{body}"


def _category_text(categories) -> str:
    if not categories:
        return "No expenses recorded."
    return formatting.format_category_table(categories)


def _budget_text(statuses) -> str:
    if not statuses:
        return "No budgets are set for this month."
    return (
        f"{formatting.format_budget_table(statuses)}\n\n"
        f"{formatting.format_exceeded_budgets(statuses)}"
    )


def handle_export(args: argparse.Namespace, services: Services) -> int:
    result = services.exporter.export_to_csv(
        args.output, _filter_from_args(args), overwrite=args.overwrite
    )
    if result.row_count == 0:
        print(f"No transactions matched, so {result.path} contains only the headings.")
    else:
        print(f"Exported {result.row_count} transaction(s) to {result.path}.")
    print("Note: exported files contain private financial data; store them safely.")
    return EXIT_OK


Handler = Callable[[argparse.Namespace, Services], int]

HANDLERS: dict[str, Handler] = {
    "init": handle_init,
    "add": handle_add,
    "list": handle_list,
    "update": handle_update,
    "delete": handle_delete,
    "summary": handle_summary,
    "budget": handle_budget,
    "report": handle_report,
    "export": handle_export,
}


def dispatch(args: argparse.Namespace, services: Services) -> int:
    """Run the handler for the parsed command and return its exit code."""
    return HANDLERS[args.command](args, services)

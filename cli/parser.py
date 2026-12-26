"""Builds the argparse command-line interface (no business logic here)."""

from __future__ import annotations

import argparse

from config import DEFAULT_EXPORT_PATH, DEFAULT_TOP_CATEGORIES

_EPILOG = """\
examples:
  python main.py add --type expense --amount 250 --category food --description "Lunch"
  python main.py list --type expense --month 12 --year 2026
  python main.py summary --month 12 --year 2026
  python main.py budget set --category food --amount 3000 --month 12 --year 2026
  python main.py report --month 12 --year 2026
  python main.py export --output exports/transactions.csv

Run 'python main.py <command> --help' for details about one command.
"""


def _add_command(
    subparsers: argparse._SubParsersAction, name: str, summary: str
) -> argparse.ArgumentParser:
    """Create one subcommand parser with consistent settings."""
    return subparsers.add_parser(
        name,
        help=summary,
        description=summary,
        allow_abbrev=False,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )


def _add_filter_options(parser: argparse.ArgumentParser) -> None:
    """Options shared by ``list`` and ``export`` (all optional, combinable)."""
    group = parser.add_argument_group("filters (all optional, combined with AND)")
    group.add_argument("--type", dest="transaction_type", metavar="{income,expense}")
    group.add_argument("--category", help="category name, e.g. food")
    group.add_argument(
        "--from",
        dest="from_date",
        metavar="YYYY-MM-DD",
        help="earliest transaction date (inclusive)",
    )
    group.add_argument(
        "--to",
        dest="to_date",
        metavar="YYYY-MM-DD",
        help="latest transaction date (inclusive)",
    )
    group.add_argument(
        "--month", metavar="1-12", help="month (year defaults to this year)"
    )
    group.add_argument("--year", metavar="YYYY", help="year")
    group.add_argument(
        "--search", metavar="TEXT", help="text contained in the description"
    )


def build_parser() -> argparse.ArgumentParser:
    """Create the root parser with every subcommand."""
    parser = argparse.ArgumentParser(
        prog="python main.py",
        description="Personal Finance Tracker - record income and expenses, "
        "set monthly budgets and view reports. Amounts are in rupees (INR).",
        epilog=_EPILOG,
        allow_abbrev=False,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        "--db",
        metavar="PATH",
        help="database file (default: per-user data folder, "
        "or the PFT_DB_PATH environment variable)",
    )
    parser.add_argument(
        "--debug",
        action="store_true",
        help="show full error details (for troubleshooting)",
    )
    commands = parser.add_subparsers(dest="command", metavar="<command>", required=True)

    _add_command(commands, "init", "Create the database if it does not exist yet.")

    add = _add_command(commands, "add", "Add an income or expense transaction.")
    add.add_argument(
        "--type", dest="transaction_type", required=True, metavar="{income,expense}"
    )
    add.add_argument("--amount", required=True, help="amount in rupees, e.g. 150.50")
    add.add_argument("--category", required=True, help="category valid for the type")
    add.add_argument("--description", help="optional note")
    add.add_argument("--date", metavar="YYYY-MM-DD", help="default: today")

    listing = _add_command(commands, "list", "List transactions, newest first.")
    _add_filter_options(listing)

    update = _add_command(commands, "update", "Update a transaction by ID.")
    update.add_argument("--id", required=True, help="transaction ID")
    update.add_argument("--amount", help="new amount in rupees")
    update.add_argument("--type", dest="transaction_type", metavar="{income,expense}")
    update.add_argument("--category")
    update.add_argument("--description", help='new note ("" clears it)')
    update.add_argument("--date", metavar="YYYY-MM-DD")

    delete = _add_command(commands, "delete", "Delete a transaction by ID.")
    delete.add_argument("--id", required=True, help="transaction ID")
    delete.add_argument(
        "--yes", action="store_true", help="skip the confirmation prompt"
    )

    summary = _add_command(commands, "summary", "Show income, expense and net totals.")
    summary.add_argument("--month", metavar="1-12")
    summary.add_argument("--year", metavar="YYYY")

    budget = _add_command(commands, "budget", "Set or view monthly budgets.")
    budget_commands = budget.add_subparsers(
        dest="budget_command", metavar="<action>", required=True
    )
    budget_set = _add_command(
        budget_commands, "set", "Create or update a monthly budget."
    )
    target = budget_set.add_mutually_exclusive_group(required=True)
    target.add_argument("--category", help="expense category to limit")
    target.add_argument(
        "--overall", action="store_true", help="set the overall budget for all expenses"
    )
    budget_set.add_argument("--amount", required=True, help="budget in rupees")
    budget_set.add_argument("--month", metavar="1-12", help="default: this month")
    budget_set.add_argument("--year", metavar="YYYY", help="default: this year")
    budget_show = _add_command(
        budget_commands, "show", "Show budgets, spending and remaining amounts."
    )
    budget_show.add_argument("--month", metavar="1-12", help="default: this month")
    budget_show.add_argument("--year", metavar="YYYY", help="default: this year")

    report = _add_command(commands, "report", "Generate a monthly financial report.")
    report.add_argument("--month", metavar="1-12", help="default: this month")
    report.add_argument("--year", metavar="YYYY", help="default: this year")
    report.add_argument(
        "--section",
        choices=["all", "summary", "categories", "comparison", "top", "budgets"],
        default="all",
        help="show one part of the report (default: all)",
    )
    report.add_argument(
        "--top",
        type=int,
        default=DEFAULT_TOP_CATEGORIES,
        help="how many top spending categories (default: %(default)s)",
    )

    export = _add_command(commands, "export", "Export transactions to a CSV file.")
    export.add_argument(
        "--output",
        default=DEFAULT_EXPORT_PATH,
        metavar="PATH",
        help="CSV file to create (default: %(default)s)",
    )
    export.add_argument(
        "--overwrite", action="store_true", help="replace the file if it already exists"
    )
    _add_filter_options(export)
    return parser

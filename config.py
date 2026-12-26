"""Application-wide constants and configuration helpers.

Every fixed business value (categories, currency, limits, exit codes) lives
here so it is defined exactly once. This module imports nothing from the rest
of the project, so any module can import it without causing circular imports.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path
from types import MappingProxyType

# --- Storage ---------------------------------------------------------------
APP_DIR_NAME = "personal-finance-tracker"
DB_ENV_VAR = "PFT_DB_PATH"
DB_FILENAME = "finance.db"
DEFAULT_EXPORT_PATH = "exports/transactions.csv"

# --- Currency (BR-12: INR only) ---------------------------------------------
CURRENCY_CODE = "INR"
CURRENCY_SYMBOL = "₹"
CURRENCY_FALLBACK_SYMBOL = "Rs. "  # used when the terminal cannot show the rupee sign
PAISE_PER_RUPEE = 100
MAX_AMOUNT_RUPEES = 1_000_000_000  # one billion rupees per transaction
MAX_AMOUNT_PAISE = MAX_AMOUNT_RUPEES * PAISE_PER_RUPEE

# --- Transactions and categories ---------------------------------------------
INCOME = "income"
EXPENSE = "expense"
TRANSACTION_TYPES = (INCOME, EXPENSE)
MAX_DESCRIPTION_LENGTH = 200

INCOME_CATEGORIES = ("Salary", "Freelancing", "Allowance", "Investments", "Other")
EXPENSE_CATEGORIES = (
    "Food",
    "Transportation",
    "Shopping",
    "Education",
    "Entertainment",
    "Healthcare",
    "Bills",
    "Other",
)
CATEGORIES_BY_TYPE = MappingProxyType(
    {INCOME: INCOME_CATEGORIES, EXPENSE: EXPENSE_CATEGORIES}
)

# --- Budgets and reports -------------------------------------------------------
OVERALL_BUDGET_CATEGORY = "Overall"  # reserved; never a valid transaction category
BUDGET_WARNING_PERCENT = 80
DEFAULT_TOP_CATEGORIES = 3
MIN_YEAR = 1900
MAX_YEAR = 9999

# --- Process exit codes ---------------------------------------------------------
EXIT_OK = 0
EXIT_ERROR = 1  # validation problems, unknown IDs, other application errors
EXIT_USAGE = 2  # argparse usage errors (argparse uses 2 by itself)
EXIT_DATABASE = 3
EXIT_EXPORT = 4
EXIT_INTERRUPTED = 130


def default_database_path() -> Path:
    """Return where the database lives unless the user chooses another path.

    Order of precedence: the ``PFT_DB_PATH`` environment variable, then a
    per-user application-data folder that depends on the operating system.
    The ``--db`` command-line option (handled in main.py) overrides both.
    """
    override = os.environ.get(DB_ENV_VAR)
    if override:
        return Path(override).expanduser()
    return _user_data_dir() / DB_FILENAME


def _user_data_dir() -> Path:
    """Return the conventional per-user data folder for this operating system."""
    if sys.platform == "win32":
        base = os.environ.get("APPDATA") or str(Path.home() / "AppData" / "Roaming")
        return Path(base) / APP_DIR_NAME
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / APP_DIR_NAME
    xdg_home = os.environ.get("XDG_DATA_HOME")
    base_dir = Path(xdg_home) if xdg_home else Path.home() / ".local" / "share"
    return base_dir / APP_DIR_NAME

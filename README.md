# Personal Finance Tracker

A lightweight, offline-first **command-line application** for recording income and
expenses, setting monthly budgets and generating financial reports. All data stays
in a local SQLite database on your own computer. No internet connection, account or
bank integration is needed.

Built with **Python 3.11+** and the standard library only. Money is handled with
`Decimal` and stored as **integer paise**, never floating point.

## Features

- Add, list, update and delete **income** and **expense** transactions
- Predefined categories, checked for compatibility with the transaction type
  (for example, *Food* is rejected as an income category)
- **Financial summary**: total income, total expenses, net cash flow, transaction count,
  highest expense and average expense, for all time, a year or a single month
- **Monthly budgets**: one overall budget plus one per expense category, with spent,
  remaining, utilization percentage and exceeded/warning status
- **Filters** by type, category, date range, month, year and description text
  (filters can be combined)
- **Reports**: monthly summary, category-wise expenses, income vs expenses,
  top spending categories, budget utilization
- **CSV export** with filters, custom output path and no silent overwriting
- Strict validation, friendly error messages, predictable exit codes
- 300+ automated tests (pytest) using temporary databases

## Technology stack

| Purpose            | Technology                         |
|--------------------|------------------------------------|
| Language           | Python 3.11 or newer               |
| Database           | SQLite through the built-in `sqlite3` |
| CLI                | `argparse`                         |
| Money              | `decimal.Decimal` + integer paise  |
| Dates              | `datetime`, `calendar`             |
| File system / CSV  | `pathlib`, `csv`                   |
| Tests              | `pytest`                           |

## Installation

Requirements: Python 3.11+ (check with `python --version`).

**Windows (PowerShell)**

```powershell
cd personal-finance-tracker
python -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python main.py init
```

If PowerShell blocks the activation script, run
`Set-ExecutionPolicy -Scope Process -ExecutionPolicy RemoteSigned` first.

**Linux / macOS**

```bash
cd personal-finance-tracker
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python main.py init
```

`requirements.txt` only contains `pytest` (needed for the tests). The application
itself has no third-party dependencies.

## Database setup and location

The database is created automatically on first use (or explicitly with
`python main.py init`). Running any command again is always safe: existing records
are never deleted.

Default location (per user):

| System  | Path |
|---------|------|
| Windows | `%APPDATA%\personal-finance-tracker\finance.db` |
| macOS   | `~/Library/Application Support/personal-finance-tracker/finance.db` |
| Linux   | `~/.local/share/personal-finance-tracker/finance.db` (or `$XDG_DATA_HOME/...`) |

Choose another location with `--db PATH` (placed before the command) or the
`PFT_DB_PATH` environment variable:

```bash
python main.py --db ./my-finances.db summary
```

## Usage

```bash
python main.py add --type expense --amount 250 --category food --description "Lunch"
python main.py add --type income --amount 15000 --category allowance
python main.py list --type expense
python main.py update --id 1 --amount 300
python main.py delete --id 1
python main.py summary --month 12 --year 2026
python main.py budget set --category food --amount 3000 --month 12 --year 2026
python main.py budget set --overall --amount 20000 --month 12 --year 2026
python main.py budget show --month 12 --year 2026
python main.py report --month 12 --year 2026
python main.py export --output exports/transactions.csv
```

Use `python main.py --help` or `python main.py <command> --help` for full details.

### Command reference

| Command | Purpose | Main options |
|---------|---------|--------------|
| `init` | Create the database if needed | |
| `add` | Add a transaction | `--type` `--amount` `--category` `[--description]` `[--date YYYY-MM-DD]` |
| `list` | List transactions (newest first) | `--type` `--category` `--from` `--to` `--month` `--year` `--search` |
| `update` | Change a transaction | `--id` plus any of `--amount` `--type` `--category` `--description` `--date` |
| `delete` | Delete a transaction (asks to confirm) | `--id` `[--yes]` |
| `summary` | Totals and metrics | `[--month]` `[--year]` |
| `budget set` | Create or update a budget | `--category NAME` or `--overall`, `--amount`, `[--month]` `[--year]` |
| `budget show` | Budgets with spending and status | `[--month]` `[--year]` |
| `report` | Monthly report | `[--month]` `[--year]` `[--section]` `[--top N]` |
| `export` | Export to CSV | `[--output PATH]` `[--overwrite]` plus the `list` filters |

### Behaviour worth knowing

- **Amounts** are in rupees: `150.50` is stored as `15050` paise. More than two
  decimal places, zero, negative values, commas and symbols are rejected (never
  silently rounded).
- **Dates** must be `YYYY-MM-DD`. If `--date` is omitted on `add`, today's date is used.
- **Month/year defaults**: `budget` and `report` use the current month and year when
  omitted. `summary` with no options covers all time; `--year` alone gives a whole
  year; `--month` alone uses the current year. `list` and `export` accept the same
  month/year filters, which cannot be combined with `--from/--to`.
- **Budget status**: `OK` below 80% used, `WARNING` from 80% up to and including
  100%, `EXCEEDED` only when spending is strictly above the budget. Overall and
  category budgets are calculated independently; income is never counted. The
  "Used" percentage is truncated (not rounded) to two decimals, so `80.00%` and
  `100.00%` only appear when that level has really been reached.
- **Overall budget** is stored under the reserved name `Overall` and can only be set
  with `--overall`/`--category overall`; it is not a valid transaction category.
- **Exit codes**: `0` success, `1` invalid input or not found, `2` usage error,
  `3` database problem, `4` export problem.
- **CSV files** contain `Transaction ID, Date, Type, Category, Description, Amount`
  with amounts like `150.50`. Existing files are never overwritten unless you pass
  `--overwrite`. Descriptions that start with `= + - @` get a leading apostrophe so
  spreadsheets do not run them as formulas.

### Example output

```text
$ python main.py summary --month 12 --year 2026
Financial Summary - December 2026
=================================
Total income     : ₹35,000.00
Total expenses   : ₹4,800.74
Net cash flow    : ₹30,199.26
Transactions     : 6
Highest expense  : ₹2,800.00 (Food on 2026-12-08)
Average expense  : ₹1,200.19

Note: net cash flow is income minus expenses for this period only. It is not
your bank balance.
```

```text
$ python main.py budget show --month 12 --year 2026
Budgets - December 2026
=======================
Category          Budget      Spent  Remaining    Used  Status
-------------  ---------  ---------  ---------  ------  -------
Overall        ₹5,000.00  ₹4,800.74    ₹199.26  96.01%  WARNING
Entertainment    ₹500.00    ₹499.99      ₹0.01  99.99%  WARNING
Food           ₹3,500.00  ₹3,100.00    ₹400.00  88.57%  WARNING

No budgets have been exceeded.
```

### Screenshots / demo

> _Add your own terminal screenshots or a short recording here, for example
> `docs/demo.png`, after running the commands above on your machine._

## Project structure

```text
personal-finance-tracker/
├── main.py                  # Entry point: parse, run, report errors, exit code
├── config.py                # Constants: categories, limits, exit codes, DB path
├── database.py              # SQLite connections, schema, commit/rollback
├── exceptions.py            # Application-specific exceptions
├── cli/
│   ├── parser.py            # argparse definitions
│   ├── commands.py          # Command handlers
│   └── formatting.py        # Terminal tables and messages
├── models/
│   ├── transaction.py       # Transaction, TransactionFilter
│   ├── budget.py            # Budget, BudgetStatus
│   └── summary.py           # Summary and report result objects
├── repositories/
│   ├── transaction_repository.py   # All SQL for transactions
│   └── budget_repository.py        # All SQL for budgets
├── services/
│   ├── transaction_service.py      # Transaction business rules
│   ├── budget_service.py           # Budget rules and calculations
│   ├── report_service.py           # Summary and reports
│   └── export_service.py           # CSV export
├── utils/
│   ├── currency.py          # Rupee/paise conversion and formatting
│   ├── validators.py        # Input validation
│   └── dates.py             # Month boundaries and reporting periods
├── tests/                   # pytest suite
├── exports/                 # Default folder for CSV exports (contents ignored by Git)
├── pytest.ini
├── requirements.txt
└── .gitignore
```

Layers: **CLI** (`main.py`, `cli/`) → **services** (business rules) → **repositories**
(SQL) → **database**. Models and utilities are shared by all layers. Each layer
only calls the layer directly below it.

## Testing

```bash
python -m pytest              # run everything
python -m pytest -v           # list each test
python -m pytest tests/test_budgets.py   # one file
```

Tests use temporary SQLite files and never touch your real database. They cover
transactions, validation, currency conversion, summaries, budgets (including exactly
80% and exactly 100% utilization), filtering, persistence, constraints, rollback,
CSV export and the command-line interface.

## Limitations

- Single user, single local database, no authentication
- INR only; no currency conversion
- Predefined categories only (no custom categories yet)
- Budgets can be created and updated but not deleted from the CLI
- Descriptions with wide (CJK) characters may misalign terminal tables
- No import, backup/restore, recurring transactions or graphical interface
- Exported CSV files are plain text and contain sensitive financial data

## Privacy

Nothing is ever sent over the network. Keep your database file and CSV exports
private, and do not commit them to Git (the included `.gitignore` already excludes them).

## License

Add the license of your choice (for example MIT) before publishing.

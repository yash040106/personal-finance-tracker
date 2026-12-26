# Personal Finance Tracker

A Python command-line application for tracking personal income, expenses, monthly budgets, and financial reports. It stores data locally in SQLite and works offline.

Built for Python 3.11+. The application uses Python's standard library; `pytest` is only needed to run the test suite. Monetary values are handled with `Decimal` and stored as integer paise to avoid floating-point rounding errors.

## Features

- Add, view, update, and delete income and expense transactions
- Predefined transaction categories, validated against transaction type
- Financial summaries with income, expenses, net cash flow, transaction count, highest expense, and average expense
- Monthly overall and category budgets, including spending, remaining balance, utilization, and budget status
- Transaction filters for type, category, date range, month, year, and description
- Reports for monthly totals, category spending, income versus expenses, top spending categories, and budget utilization
- CSV export with filters, a custom output path, and overwrite protection
- Input validation and clear error messages

## Requirements

- Python 3.11 or newer
- `pytest` to run the tests

## Installation

Clone or download the repository, then open a terminal in the project directory.

### Windows (PowerShell)

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python main.py init
```

If PowerShell blocks virtual-environment activation, run:

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy RemoteSigned
```

Then activate the environment again.

### Linux and macOS

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python main.py init
```

The application itself has no third-party runtime dependencies. `requirements.txt` installs `pytest` for testing.

## Database

The SQLite database is created automatically the first time the application runs. You can also create it explicitly:

```bash
python main.py init
```

The default database location is:

| Operating system | Default location |
|---|---|
| Windows | `%APPDATA%\personal-finance-tracker\finance.db` |
| macOS | `~/Library/Application Support/personal-finance-tracker/finance.db` |
| Linux | `~/.local/share/personal-finance-tracker/finance.db` (or `$XDG_DATA_HOME/...`) |

To use a different database, pass `--db PATH` before the command or set the `PFT_DB_PATH` environment variable:

```bash
python main.py --db ./my-finances.db summary
```

## Usage

Examples:

```bash
# Add transactions
python main.py add --type expense --amount 250 --category food --description "Lunch"
python main.py add --type income --amount 15000 --category allowance

# View and manage transactions
python main.py list --type expense
python main.py update --id 1 --amount 300
python main.py delete --id 1

# View a summary
python main.py summary --month 12 --year 2026

# Set and view budgets
python main.py budget set --category food --amount 3000 --month 12 --year 2026
python main.py budget set --overall --amount 20000 --month 12 --year 2026
python main.py budget show --month 12 --year 2026

# Generate a report and export transactions
python main.py report --month 12 --year 2026
python main.py export --output exports/transactions.csv
```

Use `python main.py --help` or `python main.py COMMAND --help` to see the available options.

### Command reference

| Command | Purpose |
|---|---|
| `init` | Create the database if it does not exist |
| `add` | Add an income or expense transaction |
| `list` | List transactions, with optional filters |
| `update` | Update an existing transaction |
| `delete` | Delete a transaction (confirmation required unless `--yes` is used) |
| `summary` | Display financial totals and metrics |
| `budget set` | Create or update an overall or category budget |
| `budget show` | Display budgets and their current status |
| `report` | Generate a monthly financial report |
| `export` | Export transactions to CSV |

### Input and calculation rules

- **Amounts:** Enter amounts in rupees. For example, `150.50` is stored as `15050` paise. Zero, negative values, commas, currency symbols, and amounts with more than two decimal places are rejected.
- **Dates:** Use `YYYY-MM-DD`. If `--date` is omitted when adding a transaction, today's date is used.
- **Reporting periods:** `budget` and `report` default to the current month and year. `summary` without date options covers all time; `--year` selects a full year, and `--month` without `--year` uses the current year.
- **Filters:** `list` and `export` support month and year filters, or a `--from`/`--to` date range. These filter styles cannot be combined.
- **Budget status:** `OK` means less than 80% of the budget has been used; `WARNING` means 80% through 100%; `EXCEEDED` means spending is greater than the budget. Overall and category budgets are calculated separately, using expenses only.
- **Overall budget:** The reserved category name `Overall` is used for the overall budget. Set it with `--overall` or `--category overall`; it is not a transaction category.
- **Exit codes:** `0` for success, `1` for invalid input or a missing record, `2` for command usage errors, `3` for database errors, and `4` for export errors.
- **CSV export:** Amounts are written in rupees. Existing files are not overwritten unless `--overwrite` is specified. Descriptions beginning with `=`, `+`, `-`, or `@` are prefixed with an apostrophe to reduce the risk of spreadsheet formula execution.

## Project structure

```text
personal-finance-tracker/
├── main.py
├── config.py
├── database.py
├── exceptions.py
├── cli/
├── models/
├── repositories/
├── services/
├── utils/
├── tests/
├── exports/
├── pytest.ini
├── requirements.txt
└── .gitignore
```

The code is organized into layers:

- `cli/` handles command-line input and output.
- `services/` contains application rules and calculations.
- `repositories/` handles database queries.
- `models/` defines the main data structures.
- `utils/` contains shared helpers.
- `tests/` contains the automated test suite.

## Run the tests

Activate your virtual environment, then run:

```bash
python -m pytest
```

For more detailed output:

```bash
python -m pytest -v
```

To run one test file:

```bash
python -m pytest tests/test_budgets.py
```

The tests use temporary SQLite databases so they do not modify your personal finance database.

## Limitations

- Designed for one user and one local database; there is no authentication.
- Supports INR only; currency conversion is not available.
- Uses predefined categories; custom categories are not currently supported.
- Budgets can be created and updated, but not deleted through the CLI.
- Wide characters (such as some CJK characters) may affect terminal table alignment.
- Import, backup and restore, recurring transactions, and a graphical interface are not included.
- CSV exports are plain-text files and may contain sensitive financial information.

## Privacy

The application stores financial records in a local SQLite database and does not send them to a remote service. Keep the database and exported CSV files private. The included `.gitignore` is configured to exclude local database and export data; check `git status` before committing.

## License

This project is licensed under the [MIT License](LICENSE).

Copyright (c) 2026 Yash Gupta.

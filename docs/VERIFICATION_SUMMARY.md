# Verification Summary - Personal Finance Tracker v1.0

## Features implemented (all PRD Version 1.0 MVP requirements)

| PRD area | Status |
|----------|--------|
| FR-01 Add / list / update / delete transactions (delete asks for confirmation) | Implemented |
| FR-02 Predefined income and expense categories, type compatibility enforced | Implemented |
| FR-03 Summary: income, expenses, net cash flow, count, highest and average expense; all time / year / month | Implemented |
| FR-04 Overall and category monthly budgets; create/update; spent, remaining, utilization, exceeded; no duplicates | Implemented |
| FR-05 Filters: type, category, date range, month, year (+ description text); combinable; empty-state message | Implemented |
| FR-06 Reports: monthly summary, category-wise expenses, income vs expenses, top categories, budget utilization | Implemented |
| FR-07 SQLite persistence, parameterized SQL, commit/rollback, corrupted/missing DB handled | Implemented |
| FR-08 CSV export with filters, custom path, headings, no silent overwrite (`--overwrite`) | Implemented |
| BR-01..BR-12, NFRs, error table (PRD 12.2), exit codes | Implemented |
| README, `.gitignore`, `requirements.txt`, tests | Delivered |

Money: `Decimal` parsing, integer **paise** everywhere (no `float`), over-precision rejected, zero/negative rejected.

## Tests executed

| Item | Result |
|------|--------|
| Automated tests (pytest) | **336 collected, 336 passed, 0 failed** |
| Python versions used | **3.12.3** (development) and **3.11.15** (fresh virtual environment created from the unzipped delivery ZIP, only `requirements.txt` installed) |
| SQLite library | 3.45.1 |
| Coverage of application code | 99% (`pytest-cov`) |
| Real command-line runs | add, list (4 filter styles), update (valid/invalid/unknown ID), delete (cancel / confirm / `--yes` / unknown ID), summary (all time / month / invalid month), budget set/show (create, update, income-category rejection), report (all sections), export (create, refuse overwrite -> exit 4, overwrite), invalid amount/date/category, usage error, default database location - each run as a separate process |
| Database inspected directly | Schema and constraints read from `sqlite_master`; amounts confirmed as `INTEGER` paise; data present across processes |
| CSV inspected | Headings, rows, plain two-decimal amounts |
| `.gitignore` checked | Database and export files are ignored in a test repository |
| Proposed Git history checked | Each of the 10 recommended commits imports cleanly; tests pass at the tests commit (no real commits made) |
| PDF vs source | Every non-blank line of all 24 application files and 12 test files (3,667 lines) found in the PDF text, in order; SHA-256 prefixes printed in the PDF match all 41 files in the ZIP |

One defect was found during verification and fixed before delivery: the budget "Used" percentage was
rounded, so ₹2,399.99 of ₹3,000 displayed as `80.00%` while the status was still `OK`. Utilization is now
truncated to two decimals (tests added), so `80.00%` / `100.00%` appear only when really reached.

## Known limitations

- **Not run on Windows or macOS.** The code uses `pathlib`, `sqlite3`, `csv`, `argparse` and OS-aware paths, and the Windows/macOS path rules are unit-tested by simulation, but real execution was only done on Linux. The optional GitHub Actions snippet in the publishing guide would verify all three systems.
- Python versions other than 3.11 and 3.12 were not tested (the PRD requires 3.11+).
- Single user, single local database, INR only, predefined categories only.
- Budgets can be created and updated but not deleted (not required by the PRD).
- Descriptions with wide (CJK) characters may misalign terminal tables.
- README has a screenshots/demo placeholder; no screenshots were produced.
- PDF typography: Times New Roman is not installed in the build environment, so the PDF uses **Liberation Serif** (metric-compatible with Times New Roman) at 12 pt for body text; source code is 8.3 pt monospace so that 88-character lines fit the A4 page without wrapping. The PDF is 178 pages.
- No Git commits were made and nothing was published to GitHub.

## Exact commands to install and run

**Windows (PowerShell), Linux and macOS use the same Python commands; only activation differs.**

```powershell
# Windows PowerShell
cd personal-finance-tracker
python -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python main.py init
python -m pytest
```

```bash
# Linux / macOS
cd personal-finance-tracker
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python main.py init
python -m pytest
```

```bash
# Representative usage (any system)
python main.py add --type expense --amount 250 --category food --description "Lunch"
python main.py add --type income --amount 15000 --category allowance
python main.py list
python main.py update --id 1 --amount 300
python main.py summary
python main.py budget set --category food --amount 3000 --month 12 --year 2026
python main.py budget show --month 12 --year 2026
python main.py report --month 12 --year 2026
python main.py export --output exports/transactions.csv
python main.py delete --id 1
```

Expected test result: `336 passed`.

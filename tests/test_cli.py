"""End-to-end tests that drive the real command-line entry point."""

from __future__ import annotations

import csv

import pytest

import main as app
from config import EXIT_DATABASE, EXIT_ERROR, EXIT_EXPORT, EXIT_OK, EXIT_USAGE


@pytest.fixture
def run(tmp_path, capsys):
    """Run ``main(...)`` against a temporary database and return the results."""
    db_path = tmp_path / "cli.db"

    def _run(*args: str):
        code = app.main(["--db", str(db_path), *args])
        captured = capsys.readouterr()
        return code, captured.out, captured.err

    _run.db_path = db_path
    return _run


def _add_expense(run, amount="250", category="food", date="2026-12-03", desc="Lunch"):
    return run(
        "add",
        "--type",
        "expense",
        "--amount",
        amount,
        "--category",
        category,
        "--description",
        desc,
        "--date",
        date,
    )


def test_add_and_list(run):
    code, out, err = _add_expense(run)
    assert code == EXIT_OK and err == ""
    assert "Added expense #1: ₹250.00 in Food on 2026-12-03." in out
    code, out, _ = run("list")
    assert code == EXIT_OK
    assert "Lunch" in out and "₹250.00" in out and "1 transaction(s) shown." in out


def test_list_empty_state_messages(run):
    assert "No transactions yet" in run("list")[1]
    _add_expense(run)
    assert "No transactions match your filters." in run("list", "--type", "income")[1]


def test_invalid_input_gives_a_friendly_error_not_a_traceback(run):
    code, out, err = run(
        "add", "--type", "expense", "--amount", "-5", "--category", "food"
    )
    assert code == EXIT_ERROR
    assert err.startswith("Error: Amount must be greater than zero.")
    assert "Traceback" not in out + err
    assert "No transactions yet" in run("list")[1]  # nothing was saved


@pytest.mark.parametrize(
    "extra",
    [
        ["--amount", "abc", "--category", "food"],
        ["--amount", "10.123", "--category", "food"],
        ["--amount", "10", "--category", "salary"],
        ["--amount", "10", "--category", "food", "--date", "2026-02-30"],
    ],
)
def test_add_validation_errors_exit_with_code_1(run, extra):
    code, _, err = run("add", "--type", "expense", *extra)
    assert code == EXIT_ERROR
    assert err.startswith("Error:")


def test_missing_required_option_is_a_usage_error(run, capsys):
    with pytest.raises(SystemExit) as info:
        run("add", "--type", "expense")
    assert info.value.code == EXIT_USAGE
    assert "--amount" in capsys.readouterr().err


def test_no_command_is_a_usage_error(run):
    with pytest.raises(SystemExit) as info:
        run()
    assert info.value.code == EXIT_USAGE


def test_help_works_for_root_and_subcommands(run, capsys):
    for argv in (
        ["--help"],
        ["add", "--help"],
        ["budget", "set", "--help"],
        ["report", "--help"],
        ["export", "--help"],
    ):
        with pytest.raises(SystemExit) as info:
            run(*argv)
        assert info.value.code == 0
        assert "usage:" in capsys.readouterr().out


def test_update_changes_the_record(run):
    _add_expense(run)
    code, out, _ = run("update", "--id", "1", "--amount", "300")
    assert code == EXIT_OK and "₹300.00" in out
    assert "₹300.00" in run("list")[1]


def test_update_without_fields_or_with_unknown_id(run):
    _add_expense(run)
    assert run("update", "--id", "1")[0] == EXIT_ERROR
    code, _, err = run("update", "--id", "99", "--amount", "5")
    assert code == EXIT_ERROR and "No transaction with ID 99" in err


def test_delete_with_yes_flag(run):
    _add_expense(run)
    code, out, _ = run("delete", "--id", "1", "--yes")
    assert code == EXIT_OK and "Deleted transaction #1." in out
    assert "No transactions yet" in run("list")[1]


def test_delete_asks_for_confirmation_and_can_be_cancelled(run, monkeypatch):
    _add_expense(run)
    monkeypatch.setattr("builtins.input", lambda prompt="": "n")
    code, out, _ = run("delete", "--id", "1")
    assert code == EXIT_OK and "Deletion cancelled" in out
    assert "Lunch" in run("list")[1]


def test_delete_confirmed_with_y(run, monkeypatch):
    _add_expense(run)
    monkeypatch.setattr("builtins.input", lambda prompt="": "y")
    assert "Deleted transaction #1." in run("delete", "--id", "1")[1]
    assert "No transactions yet" in run("list")[1]


def test_delete_with_no_input_available_cancels(run, monkeypatch):
    _add_expense(run)

    def no_input(prompt=""):
        raise EOFError

    monkeypatch.setattr("builtins.input", no_input)
    assert "Deletion cancelled" in run("delete", "--id", "1")[1]
    assert "Lunch" in run("list")[1]


def test_delete_unknown_id_fails_without_prompting(run, monkeypatch):
    monkeypatch.setattr("builtins.input", lambda prompt="": pytest.fail("prompted"))
    code, _, err = run("delete", "--id", "5")
    assert code == EXIT_ERROR and "No transaction with ID 5" in err


def test_summary_matches_the_prd_example(run):
    run(
        "add",
        "--type",
        "income",
        "--amount",
        "20000",
        "--category",
        "salary",
        "--date",
        "2026-12-01",
    )
    _add_expense(run, "4500", "bills")
    _add_expense(run, "3000", "food")
    code, out, _ = run("summary", "--month", "12", "--year", "2026")
    assert code == EXIT_OK
    assert "December 2026" in out
    assert "Total income     : ₹20,000.00" in out
    assert "Total expenses   : ₹7,500.00" in out
    assert "Net cash flow    : ₹12,500.00" in out
    assert "bank balance" in out


def test_summary_of_empty_database(run):
    code, out, _ = run("summary")
    assert code == EXIT_OK
    assert "No transactions recorded for this period." in out
    assert "Average expense  : N/A" in out and "Highest expense  : N/A" in out


def test_summary_with_bad_month_fails(run):
    code, _, err = run("summary", "--month", "13", "--year", "2026")
    assert code == EXIT_ERROR and "Month must be a number from 1 to 12" in err


def test_budget_set_and_show(run):
    _add_expense(run, "2700", "food")
    code, out, _ = run(
        "budget",
        "set",
        "--category",
        "food",
        "--amount",
        "3000",
        "--month",
        "12",
        "--year",
        "2026",
    )
    assert (
        code == EXIT_OK and "Created Food budget for December 2026: ₹3,000.00." in out
    )
    assert (
        "Updated Food budget"
        in run(
            "budget",
            "set",
            "--category",
            "food",
            "--amount",
            "3000",
            "--month",
            "12",
            "--year",
            "2026",
        )[1]
    )
    run(
        "budget",
        "set",
        "--overall",
        "--amount",
        "2000",
        "--month",
        "12",
        "--year",
        "2026",
    )
    code, out, _ = run("budget", "show", "--month", "12", "--year", "2026")
    assert code == EXIT_OK
    assert "Overall" in out and "EXCEEDED" in out and "WARNING" in out
    assert "90.00%" in out and "over by ₹700.00" in out


def test_budget_set_needs_exactly_one_target(run):
    for argv in (
        ["budget", "set", "--amount", "5"],
        ["budget", "set", "--amount", "5", "--overall", "--category", "food"],
    ):
        with pytest.raises(SystemExit) as info:
            run(*argv)
        assert info.value.code == EXIT_USAGE


def test_budget_errors(run):
    assert (
        run("budget", "set", "--category", "salary", "--amount", "5")[0] == EXIT_ERROR
    )
    assert run("budget", "set", "--category", "food", "--amount", "0")[0] == EXIT_ERROR


def test_budget_show_empty_state(run):
    code, out, _ = run("budget", "show", "--month", "1", "--year", "2030")
    assert code == EXIT_OK and "No budgets are set" in out


def test_report_all_sections(run):
    run(
        "add",
        "--type",
        "income",
        "--amount",
        "20000",
        "--category",
        "salary",
        "--date",
        "2026-12-01",
    )
    _add_expense(run, "3000", "food")
    _add_expense(run, "2000", "bills")
    run(
        "budget",
        "set",
        "--category",
        "food",
        "--amount",
        "2000",
        "--month",
        "12",
        "--year",
        "2026",
    )
    code, out, _ = run("report", "--month", "12", "--year", "2026")
    assert code == EXIT_OK
    for heading in (
        "Monthly Report - December 2026",
        "Expenses by category",
        "Income vs expenses",
        "Top 3 spending categories",
        "Budget utilization",
        "1 budget(s) exceeded",
    ):
        assert heading in out


def test_report_single_section_and_empty_month(run):
    code, out, _ = run(
        "report", "--month", "1", "--year", "2030", "--section", "categories"
    )
    assert code == EXIT_OK
    assert "No transactions recorded for this month." in out
    assert "No expenses recorded." in out
    assert "Income vs expenses" not in out


def test_export_creates_file_and_refuses_to_overwrite(run, tmp_path):
    _add_expense(run)
    target = tmp_path / "exports" / "out.csv"
    code, out, _ = run("export", "--output", str(target))
    assert code == EXIT_OK and "Exported 1 transaction(s)" in out
    with open(target, newline="", encoding="utf-8") as handle:
        assert list(csv.reader(handle))[1] == [
            "1",
            "2026-12-03",
            "expense",
            "Food",
            "Lunch",
            "250.00",
        ]
    code, _, err = run("export", "--output", str(target))
    assert code == EXIT_EXPORT and "--overwrite" in err
    assert run("export", "--output", str(target), "--overwrite")[0] == EXIT_OK


def test_export_applies_filters(run, tmp_path):
    _add_expense(run, "10", "food", "2026-12-03", "A")
    run(
        "add",
        "--type",
        "income",
        "--amount",
        "5",
        "--category",
        "salary",
        "--date",
        "2026-12-04",
    )
    target = tmp_path / "income.csv"
    assert "Exported 1" in run("export", "--output", str(target), "--type", "income")[1]


def test_list_filters_can_be_combined(run):
    _add_expense(run, "10", "food", "2026-12-03", "Alpha")
    _add_expense(run, "20", "bills", "2026-12-04", "Beta")
    _add_expense(run, "30", "food", "2026-11-04", "Gamma")
    out = run(
        "list",
        "--type",
        "expense",
        "--category",
        "food",
        "--month",
        "12",
        "--year",
        "2026",
    )[1]
    assert "Alpha" in out and "Beta" not in out and "Gamma" not in out
    out = run("list", "--from", "2026-12-04", "--to", "2026-12-31")[1]
    assert "Beta" in out and "Alpha" not in out
    assert "Gamma" in run("list", "--search", "gam")[1]


def test_list_rejects_conflicting_date_filters(run):
    code, _, err = run("list", "--from", "2026-01-01", "--month", "1")
    assert code == EXIT_ERROR and "cannot be combined" in err


def test_data_persists_between_runs(run):
    _add_expense(run)
    # every call of main() opens the database file afresh
    assert "Lunch" in run("list")[1]
    assert run.db_path.exists()


def test_init_command_is_repeatable(run):
    assert "Database ready" in run("init")[1]
    _add_expense(run)
    assert run("init")[0] == EXIT_OK
    assert "Lunch" in run("list")[1]


def test_corrupted_database_exits_with_database_code(run):
    run.db_path.write_bytes(b"garbage" * 200)
    code, _, err = run("list")
    assert code == EXIT_DATABASE and "corrupted" in err and "Traceback" not in err


def test_unexpected_errors_are_hidden_unless_debug(run, monkeypatch):
    def boom(args, services):
        raise RuntimeError("kaboom")

    monkeypatch.setattr(app, "dispatch", boom)
    code, _, err = run("list")
    assert (
        code == EXIT_ERROR
        and "Unexpected internal error" in err
        and "kaboom" not in err
    )
    with pytest.raises(RuntimeError, match="kaboom"):
        app.main(["--db", str(run.db_path), "--debug", "list"])


def test_db_path_can_come_from_the_environment(tmp_path, monkeypatch, capsys):
    target = tmp_path / "from-env.db"
    monkeypatch.setenv("PFT_DB_PATH", str(target))
    assert app.main(["init"]) == EXIT_OK
    assert target.exists()


def test_closed_output_pipe_exits_quietly(run, monkeypatch):
    def closed_pipe(args, services):
        raise BrokenPipeError

    monkeypatch.setattr(app, "dispatch", closed_pipe)
    code, _, err = run("list")
    assert code == EXIT_OK and err == ""

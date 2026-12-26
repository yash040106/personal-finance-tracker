"""Tests for CSV export."""

from __future__ import annotations

import csv

import pytest

from exceptions import ExportError
from services.export_service import CSV_HEADERS
from tests.helpers import add
from utils.validators import build_transaction_filter


def _read(path):
    with open(path, newline="", encoding="utf-8") as handle:
        return list(csv.reader(handle))


@pytest.fixture
def populated(transactions):
    add(transactions, "income", "15000", "allowance", "2026-12-01", "Pocket money")
    add(transactions, "expense", "250", "food", "2026-12-03", "Lunch")
    add(transactions, "expense", "1200.5", "bills", "2026-11-05", "Power")
    return transactions


def test_export_writes_headers_and_all_records(populated, exporter, tmp_path):
    target = tmp_path / "out.csv"
    result = exporter.export_to_csv(target)
    rows = _read(target)
    assert result.row_count == 3
    assert result.path == target
    assert tuple(rows[0]) == CSV_HEADERS
    assert rows[0] == [
        "Transaction ID",
        "Date",
        "Type",
        "Category",
        "Description",
        "Amount",
    ]
    assert rows[1:] == [  # newest first, same order as `list`
        ["2", "2026-12-03", "expense", "Food", "Lunch", "250.00"],
        ["1", "2026-12-01", "income", "Allowance", "Pocket money", "15000.00"],
        ["3", "2026-11-05", "expense", "Bills", "Power", "1200.50"],
    ]


def test_amounts_are_plain_two_decimal_rupees(transactions, exporter, tmp_path):
    for amount in ("150.5", "100", "0.05", "1234567.89"):
        add(transactions, "expense", amount, "food")
    exporter.export_to_csv(tmp_path / "out.csv")
    amounts = [row[5] for row in _read(tmp_path / "out.csv")[1:]]
    assert sorted(amounts) == sorted(["150.50", "100.00", "0.05", "1234567.89"])
    assert all("₹" not in value and "," not in value for value in amounts)


def test_export_respects_filters(populated, exporter, tmp_path):
    flt = build_transaction_filter(transaction_type="expense", month="12", year="2026")
    result = exporter.export_to_csv(tmp_path / "dec.csv", flt)
    rows = _read(tmp_path / "dec.csv")
    assert result.row_count == 1
    assert rows[1][4] == "Lunch"


def test_export_with_no_matches_writes_only_headers(populated, exporter, tmp_path):
    flt = build_transaction_filter(year="2000")
    result = exporter.export_to_csv(tmp_path / "none.csv", flt)
    assert result.row_count == 0
    assert _read(tmp_path / "none.csv") == [list(CSV_HEADERS)]


def test_export_creates_missing_folders(populated, exporter, tmp_path):
    target = tmp_path / "new" / "deeper" / "out.csv"
    exporter.export_to_csv(target)
    assert target.exists()


def test_export_accepts_a_string_path(populated, exporter, tmp_path):
    exporter.export_to_csv(str(tmp_path / "string.csv"))
    assert (tmp_path / "string.csv").exists()


def test_existing_file_is_never_silently_overwritten(populated, exporter, tmp_path):
    target = tmp_path / "out.csv"
    target.write_text("precious data", encoding="utf-8")
    with pytest.raises(ExportError, match="already exists.*--overwrite"):
        exporter.export_to_csv(target)
    assert target.read_text(encoding="utf-8") == "precious data"


def test_overwrite_replaces_the_file_and_leaves_no_temp_files(
    populated, exporter, tmp_path
):
    target = tmp_path / "out.csv"
    target.write_text("old", encoding="utf-8")
    exporter.export_to_csv(target, overwrite=True)
    assert _read(target)[0][0] == "Transaction ID"
    assert [p.name for p in tmp_path.iterdir() if p.suffix == ".tmp"] == []
    assert not any(p.name.startswith(".export-") for p in tmp_path.iterdir())


def test_overwrite_flag_on_a_new_file_just_creates_it(populated, exporter, tmp_path):
    exporter.export_to_csv(tmp_path / "fresh.csv", overwrite=True)
    assert len(_read(tmp_path / "fresh.csv")) == 4


def test_output_path_that_is_a_folder_is_rejected(populated, exporter, tmp_path):
    with pytest.raises(ExportError, match="folder"):
        exporter.export_to_csv(tmp_path)


def test_output_inside_a_file_is_rejected(populated, exporter, tmp_path):
    blocker = tmp_path / "blocker"
    blocker.write_text("x")
    with pytest.raises(ExportError, match="output folder"):
        exporter.export_to_csv(blocker / "sub" / "out.csv")


@pytest.mark.parametrize("path", ["", "   "])
def test_empty_output_path_is_rejected(populated, exporter, path):
    with pytest.raises(ExportError, match="empty"):
        exporter.export_to_csv(path)


def test_failed_export_does_not_touch_the_database(
    populated, exporter, transactions, tmp_path
):
    before = transactions.list_transactions()
    with pytest.raises(ExportError):
        exporter.export_to_csv(tmp_path)
    assert transactions.list_transactions() == before


def test_awkward_descriptions_survive_a_round_trip(transactions, exporter, tmp_path):
    texts = ['He said "hi", then left', "line one, line two", "café ₹ naïve", "a;b"]
    for text in texts:
        add(transactions, "expense", "1", "food", description=text)
    exporter.export_to_csv(tmp_path / "out.csv")
    exported = {row[4] for row in _read(tmp_path / "out.csv")[1:]}
    assert exported == set(texts)


@pytest.mark.parametrize("text", ["=1+1", "+5", "-2", "@SUM(A1)"])
def test_spreadsheet_formulas_are_neutralized(transactions, exporter, tmp_path, text):
    add(transactions, "expense", "1", "food", description=text)
    exporter.export_to_csv(tmp_path / "out.csv")
    assert _read(tmp_path / "out.csv")[1][4] == "'" + text


def test_failed_write_removes_the_partial_new_file(
    populated, exporter, tmp_path, monkeypatch
):
    def broken_writer(handle):
        raise OSError("disk full")

    monkeypatch.setattr("services.export_service.csv.writer", broken_writer)
    target = tmp_path / "out.csv"
    with pytest.raises(ExportError, match="Could not write"):
        exporter.export_to_csv(target)
    assert not target.exists()


def test_failed_overwrite_keeps_the_old_file_and_removes_the_temp_file(
    populated, exporter, tmp_path, monkeypatch
):
    target = tmp_path / "out.csv"
    target.write_text("old export", encoding="utf-8")

    def broken_writer(handle):
        raise OSError("disk full")

    monkeypatch.setattr("services.export_service.csv.writer", broken_writer)
    with pytest.raises(ExportError, match="Could not write"):
        exporter.export_to_csv(target, overwrite=True)
    assert target.read_text(encoding="utf-8") == "old export"
    assert sorted(p.name for p in tmp_path.iterdir()) == ["out.csv", "test.db"]

"""Tests for configuration helpers (database location per operating system)."""

from __future__ import annotations

from pathlib import Path

import pytest

import config


def test_environment_variable_overrides_everything(monkeypatch, tmp_path):
    monkeypatch.setenv("PFT_DB_PATH", str(tmp_path / "custom.db"))
    assert config.default_database_path() == tmp_path / "custom.db"


def test_windows_uses_appdata(monkeypatch):
    monkeypatch.delenv("PFT_DB_PATH")
    monkeypatch.setattr("sys.platform", "win32")
    monkeypatch.setenv("APPDATA", "C:/Users/me/AppData/Roaming")
    path = config.default_database_path()
    assert path == Path(
        "C:/Users/me/AppData/Roaming/personal-finance-tracker/finance.db"
    )


def test_macos_uses_application_support(monkeypatch):
    monkeypatch.delenv("PFT_DB_PATH")
    monkeypatch.setattr("sys.platform", "darwin")
    path = config.default_database_path()
    assert path.parts[-3:] == (
        "Application Support",
        "personal-finance-tracker",
        "finance.db",
    )


def test_linux_honours_xdg_data_home(monkeypatch, tmp_path):
    monkeypatch.delenv("PFT_DB_PATH")
    monkeypatch.setattr("sys.platform", "linux")
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    assert config.default_database_path() == (
        tmp_path / "personal-finance-tracker" / "finance.db"
    )


def test_linux_falls_back_to_local_share(monkeypatch):
    monkeypatch.delenv("PFT_DB_PATH")
    monkeypatch.delenv("XDG_DATA_HOME", raising=False)
    monkeypatch.setattr("sys.platform", "linux")
    path = config.default_database_path()
    assert path.parts[-4:] == (
        ".local",
        "share",
        "personal-finance-tracker",
        "finance.db",
    )


def test_every_category_list_is_unique_and_never_contains_the_reserved_name():
    for names in config.CATEGORIES_BY_TYPE.values():
        assert len(names) == len(set(names))
        assert config.OVERALL_BUDGET_CATEGORY not in names


@pytest.mark.parametrize("kind", ["income", "expense"])
def test_prd_categories_are_present(kind):
    expected = {
        "income": {"Salary", "Freelancing", "Allowance", "Investments", "Other"},
        "expense": {
            "Food",
            "Transportation",
            "Shopping",
            "Education",
            "Entertainment",
            "Healthcare",
            "Bills",
            "Other",
        },
    }
    assert set(config.CATEGORIES_BY_TYPE[kind]) == expected[kind]

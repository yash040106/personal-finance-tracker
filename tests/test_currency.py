"""Tests for money parsing, conversion and formatting (no floats anywhere)."""

from __future__ import annotations

from decimal import Decimal

import pytest

from exceptions import ValidationError
from utils.currency import (
    display_symbol,
    format_paise,
    paise_to_plain,
    parse_rupees_to_paise,
    percentage,
    round_half_up_div,
)


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("150.50", 15050),
        ("250", 25000),
        ("0.01", 1),
        (".5", 50),
        ("  99.9 ", 9990),
        ("1000000000", 100_000_000_000),
        (250, 25000),
        (Decimal("10.5"), 1050),
        (Decimal("1E+3"), 100000),
    ],
)
def test_valid_amounts_become_exact_paise(text, expected):
    assert parse_rupees_to_paise(text) == expected


def test_known_float_trap_is_exact():
    # 0.1 + 0.2 != 0.3 with floats; with paise it is exact.
    assert parse_rupees_to_paise("0.10") + parse_rupees_to_paise("0.20") == 30
    assert parse_rupees_to_paise("19.99") == 1999  # float math gives 1998.99999...


@pytest.mark.parametrize(
    "text",
    ["", "abc", "1e3", "NaN", "Infinity", "1,000", "₹5", "5 rupees", "1.2.3", "--5"],
)
def test_malformed_amounts_are_rejected(text):
    with pytest.raises(ValidationError, match="Invalid amount"):
        parse_rupees_to_paise(text)


@pytest.mark.parametrize("text", ["12.345", "1.500", "0.001"])
def test_more_than_two_decimal_places_is_rejected_not_rounded(text):
    with pytest.raises(ValidationError, match="two decimal places"):
        parse_rupees_to_paise(text)


@pytest.mark.parametrize("text", ["0", "0.00", "-5", "-0.50"])
def test_zero_and_negative_amounts_are_rejected(text):
    with pytest.raises(ValidationError, match="greater than zero"):
        parse_rupees_to_paise(text)


def test_floats_and_bools_are_rejected():
    with pytest.raises(ValidationError, match="never as floats"):
        parse_rupees_to_paise(150.5)
    with pytest.raises(ValidationError):
        parse_rupees_to_paise(True)


def test_amount_above_maximum_is_rejected():
    with pytest.raises(ValidationError, match="too large"):
        parse_rupees_to_paise("1000000000.01")


def test_paise_to_plain():
    assert paise_to_plain(15050) == "150.50"
    assert paise_to_plain(5) == "0.05"
    assert paise_to_plain(100) == "1.00"
    assert paise_to_plain(0) == "0.00"
    assert paise_to_plain(-12345) == "-123.45"


@pytest.mark.parametrize(
    ("paise", "expected"),
    [
        (0, "₹0.00"),
        (99, "₹0.99"),
        (15050, "₹150.50"),
        (99999, "₹999.99"),
        (100000, "₹1,000.00"),
        (1500000, "₹15,000.00"),
        (15000000, "₹1,50,000.00"),
        (150000000, "₹15,00,000.00"),
        (-250000, "-₹2,500.00"),
    ],
)
def test_format_paise_uses_indian_grouping(paise, expected):
    assert format_paise(paise, symbol="₹") == expected


def test_display_symbol_falls_back_when_terminal_cannot_encode_rupee():
    class AsciiStream:
        encoding = "ascii"

    class Utf8Stream:
        encoding = "utf-8"

    assert display_symbol(AsciiStream()) == "Rs. "
    assert display_symbol(Utf8Stream()) == "₹"


@pytest.mark.parametrize(
    ("numerator", "denominator", "expected"),
    [(7, 2, 4), (5, 2, 3), (1, 2, 1), (4, 3, 1), (5, 3, 2), (0, 5, 0), (6, 3, 2)],
)
def test_round_half_up_div(numerator, denominator, expected):
    assert round_half_up_div(numerator, denominator) == expected


def test_round_half_up_div_rejects_bad_input():
    with pytest.raises(ValueError):
        round_half_up_div(1, 0)
    with pytest.raises(ValueError):
        round_half_up_div(-1, 2)


@pytest.mark.parametrize(
    ("part", "whole", "expected"),
    [
        (0, 100, "0.00"),
        (80, 100, "80.00"),
        (100, 100, "100.00"),
        (1, 3, "33.33"),
        (2, 3, "66.67"),
        (1450, 1000, "145.00"),
        (1, 8, "12.50"),
    ],
)
def test_percentage(part, whole, expected):
    assert percentage(part, whole) == Decimal(expected)
    assert str(percentage(part, whole)) == expected


def test_percentage_can_truncate_instead_of_rounding():
    assert percentage(2, 3) == Decimal("66.67")
    assert percentage(2, 3, round_down=True) == Decimal("66.66")
    assert percentage(79_999, 100_000, round_down=True) == Decimal("79.99")
    assert percentage(80, 100, round_down=True) == Decimal("80.00")
    assert percentage(0, 7, round_down=True) == Decimal("0.00")


@pytest.mark.parametrize("round_down", [False, True])
def test_percentage_rejects_a_zero_or_negative_whole(round_down):
    with pytest.raises(ValueError):
        percentage(1, 0, round_down=round_down)

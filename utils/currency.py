"""Money helpers: rupee/paise conversion, formatting and safe arithmetic.

No function here ever uses ``float``. Amounts are parsed with ``Decimal`` and
stored and calculated as integer paise (1 rupee = 100 paise).
"""

from __future__ import annotations

import re
import sys
from decimal import Decimal
from typing import TextIO

from config import (
    CURRENCY_FALLBACK_SYMBOL,
    CURRENCY_SYMBOL,
    MAX_AMOUNT_RUPEES,
    PAISE_PER_RUPEE,
)
from exceptions import ValidationError

# Digits with an optional fraction and optional leading minus. Rejects commas,
# currency symbols, exponents ("1e3"), "NaN" and "Infinity" before Decimal sees them.
_AMOUNT_PATTERN = re.compile(r"-?(?:[0-9]+(?:\.[0-9]+)?|\.[0-9]+)")


def parse_rupees_to_paise(value: str | int | Decimal) -> int:
    """Convert a user-entered rupee amount to a positive integer of paise.

    Examples: ``"150.50"`` -> ``15050``; ``"250"`` -> ``25000``.

    Raises ValidationError for floats, malformed text, more than two decimal
    places, zero, negative values and amounts above the configured maximum.
    """
    if isinstance(value, (bool, float)):
        raise ValidationError(
            "Amounts must be given as text (for example 150.50), never as floats."
        )
    text = format(value, "f") if isinstance(value, Decimal) else str(value)
    text = text.strip()
    if not _AMOUNT_PATTERN.fullmatch(text):
        raise ValidationError(
            f"Invalid amount '{text}'. Use a plain number such as 250 or 150.50 "
            "(no commas, symbols or exponents)."
        )
    amount = Decimal(text)
    if -amount.as_tuple().exponent > 2:  # type: ignore[operator]
        raise ValidationError(
            f"Invalid amount '{text}'. At most two decimal places are allowed."
        )
    if amount <= 0:
        raise ValidationError("Amount must be greater than zero.")
    if amount > MAX_AMOUNT_RUPEES:
        raise ValidationError(
            f"Amount is too large. The maximum is {MAX_AMOUNT_RUPEES:,} rupees."
        )
    return int(amount * PAISE_PER_RUPEE)


def paise_to_plain(paise: int) -> str:
    """Format paise as a plain rupee string such as ``"150.50"`` (for CSV)."""
    sign = "-" if paise < 0 else ""
    rupees, remainder = divmod(abs(paise), PAISE_PER_RUPEE)
    return f"{sign}{rupees}.{remainder:02d}"


def display_symbol(stream: TextIO | None = None) -> str:
    """Return the rupee sign, or a plain-text fallback the terminal can show."""
    target = stream if stream is not None else sys.stdout
    encoding = getattr(target, "encoding", None) or "ascii"
    try:
        CURRENCY_SYMBOL.encode(encoding)
    except (UnicodeEncodeError, LookupError):
        return CURRENCY_FALLBACK_SYMBOL
    return CURRENCY_SYMBOL


def format_paise(paise: int, symbol: str | None = None) -> str:
    """Format paise for display using Indian digit grouping, e.g. ₹1,50,000.50."""
    prefix = display_symbol() if symbol is None else symbol
    sign = "-" if paise < 0 else ""
    rupees, remainder = divmod(abs(paise), PAISE_PER_RUPEE)
    return f"{sign}{prefix}{_group_indian(str(rupees))}.{remainder:02d}"


def _group_indian(digits: str) -> str:
    """Group digits as 3 then 2-2-2... from the right (1500000 -> 15,00,000)."""
    if len(digits) <= 3:
        return digits
    head, tail = digits[:-3], digits[-3:]
    groups: list[str] = []
    while len(head) > 2:
        groups.insert(0, head[-2:])
        head = head[:-2]
    if head:
        groups.insert(0, head)
    return ",".join([*groups, tail])


def round_half_up_div(numerator: int, denominator: int) -> int:
    """Divide two integers and round half up, using integers only.

    ``numerator`` must be non-negative and ``denominator`` positive.
    Example: ``round_half_up_div(7, 2)`` -> ``4`` (3.5 rounds up).
    """
    if numerator < 0 or denominator <= 0:
        raise ValueError("numerator must be >= 0 and denominator must be > 0")
    return (2 * numerator + denominator) // (2 * denominator)


def percentage(part: int, whole: int, *, round_down: bool = False) -> Decimal:
    """Return ``part / whole * 100`` with exactly two decimal places.

    By default the result is rounded half up. With ``round_down=True`` it is
    truncated instead, so a value such as 79.9997 becomes 79.99 and never
    reaches 80.00 before it really has. Done with integer arithmetic, so the
    result never depends on float rounding or on the global Decimal context.
    ``whole`` must be greater than zero.
    """
    if whole <= 0:
        raise ValueError("whole must be greater than zero")
    scaled = part * 10_000
    hundredths = scaled // whole if round_down else round_half_up_div(scaled, whole)
    return Decimal(hundredths).scaleb(-2)

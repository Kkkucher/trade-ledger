"""Field level parsing shared by all brokers.

Every function returns a clean value or raises RowError with a reason code.
Recoverable noise is fixed and reported through the `fixes` list.
"""

from __future__ import annotations

import re
from datetime import UTC, datetime
from decimal import Decimal

from ledger.models import KNOWN_CURRENCIES, RowError

BUY_WORDS = {"BUY", "B", "BOUGHT", "PURCHASE"}
SELL_WORDS = {"SELL", "S", "SOLD", "SALE"}

# Thousands groups must have exactly 3 digits, so "0,72" in a US file is an error, not 72.
# \s also covers no break and thin spaces.
# The first group of a grouped number cannot start with 0, so "0,725" (US) is not 725.
_US_NUMBER = re.compile(r"[+-]?(?:[1-9]\d{0,2}(?:[,\s]\d{3})+|\d+)(?:\.\d+)?")
_EU_NUMBER = re.compile(r"[+-]?(?:[1-9]\d{0,2}(?:[.\s]\d{3})+|\d+)(?:,\d+)?")
_DOT_DECIMAL = re.compile(r"[+-]?\d+\.\d+")
_LETTER_O_NUMBER = re.compile(r"[+-]?[\doO][\doO.,\s]*")


def _note(fixes: list[str] | None, what: str) -> None:
    if fixes is not None:
        fixes.append(what)


def clean_text(value: object, fixes: list[str] | None = None) -> str:
    text = "" if value is None else str(value)
    stripped = text.strip()
    if stripped != text:
        _note(fixes, "trimmed_spaces")
    return stripped


def parse_side(value: object, fixes: list[str] | None = None) -> str:
    word = clean_text(value, fixes).upper()
    if word in BUY_WORDS:
        return "BUY"
    if word in SELL_WORDS:
        return "SELL"
    raise RowError("bad_side", repr(value))


def parse_ticker(value: object, strip_suffix: bool = False, fixes: list[str] | None = None) -> str:
    text = clean_text(value, fixes)
    if strip_suffix and "." in text:
        text = text.rsplit(".", 1)[0].strip()
    upper = text.upper()
    if upper != text:
        _note(fixes, "ticker_case")
    if not upper:
        raise RowError("missing_ticker")
    return upper


def parse_currency(value: object, fixes: list[str] | None = None) -> str:
    code = clean_text(value, fixes).upper()
    if code not in KNOWN_CURRENCIES:
        raise RowError("unknown_currency", repr(value))
    return code


def parse_decimal(
    value: object,
    decimal_comma: bool = False,
    default: Decimal | None = None,
    fixes: list[str] | None = None,
    fix_letter_o: bool = False,
) -> Decimal:
    """Parse a number written US style (1,234.5) or EU style (1 234,5 / 1.234,5)."""
    if isinstance(value, bool):
        raise RowError("unparseable_number", repr(value))
    if isinstance(value, (Decimal, int, float)):
        number = value if isinstance(value, Decimal) else Decimal(repr(value) if isinstance(value, float) else value)
        if not number.is_finite():  # NaN or Infinity from JSON
            raise RowError("unparseable_number", repr(value))
        return number
    text = clean_text(value, fixes)
    if text == "":
        if default is not None:
            return default
        raise RowError("unparseable_number", "empty")
    if fix_letter_o and _LETTER_O_NUMBER.fullmatch(text) and any(c.isdigit() for c in text):
        text = text.replace("O", "0").replace("o", "0")
        _note(fixes, "letter_o_as_zero")
    if decimal_comma and _EU_NUMBER.fullmatch(text):
        group_chars, decimal_char = ".", ","
    elif decimal_comma and _DOT_DECIMAL.fullmatch(text):
        group_chars, decimal_char = "", "."  # EU file, but written with a decimal point
        _note(fixes, "dot_decimal_in_eu_file")
    elif not decimal_comma and _US_NUMBER.fullmatch(text):
        group_chars, decimal_char = ",", "."
    else:
        raise RowError("unparseable_number", repr(value))
    integer, _, fraction = text.partition(decimal_char)
    digits = re.sub(rf"[{re.escape(group_chars)}\s]", "", integer) if group_chars else integer
    if digits != integer:
        _note(fixes, "thousands_separator")
    return Decimal(f"{digits}.{fraction}" if fraction else digits)


def parse_date(value: object, fmt: str, fixes: list[str] | None = None) -> datetime:
    """Date only formats. The trade is placed at 00:00:00 UTC."""
    text = clean_text(value, fixes)
    try:
        day = datetime.strptime(text, fmt)
    except ValueError as exc:
        raise RowError("bad_date", repr(value)) from exc
    return day.replace(tzinfo=UTC)


def parse_iso_timestamp(value: object, fixes: list[str] | None = None) -> datetime:
    """ISO 8601 with offset. A timestamp without offset is taken as UTC."""
    text = clean_text(value, fixes)
    try:
        moment = datetime.fromisoformat(text)
    except ValueError as exc:
        raise RowError("bad_date", repr(value)) from exc
    if moment.tzinfo is None:
        _note(fixes, "assumed_utc")
        moment = moment.replace(tzinfo=UTC)
    return moment.astimezone(UTC).replace(microsecond=0)


def require_positive(value: Decimal, reason: str) -> Decimal:
    if value <= 0:
        raise RowError(reason, str(value))
    return value

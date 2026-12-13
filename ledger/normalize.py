"""Field level parsing shared by all brokers.

Every function returns a clean value or raises RowError with a reason code.
Recoverable noise is fixed and reported through the `fixes` list.
"""
from __future__ import annotations

import re
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation

from ledger.models import KNOWN_CURRENCIES, RowError

BUY_WORDS = {"BUY", "B", "BOUGHT", "PURCHASE"}
SELL_WORDS = {"SELL", "S", "SOLD", "SALE"}

# \s also covers no break and thin spaces used as thousands separators
_SPACES = re.compile(r"\s")
_PLAIN_NUMBER = re.compile(r"[+-]?(\d+(\.\d*)?|\.\d+)")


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
) -> Decimal:
    """Parse a number written US style (1,234.5) or EU style (1 234,5 / 1.234,5)."""
    if isinstance(value, Decimal):
        return value
    if isinstance(value, bool):
        raise RowError("unparseable_number", repr(value))
    if isinstance(value, int):
        return Decimal(value)
    if isinstance(value, float):
        return Decimal(repr(value))
    text = clean_text(value, fixes)
    if text == "":
        if default is not None:
            return default
        raise RowError("unparseable_number", "empty")
    compact = _SPACES.sub("", text)
    grouped = compact != text
    if decimal_comma and "," in compact:
        grouped |= "." in compact
        compact = compact.replace(".", "").replace(",", ".")
    elif not decimal_comma:
        grouped |= "," in compact
        compact = compact.replace(",", "")
    # EU value without a comma keeps its dot as the decimal point
    if grouped:
        _note(fixes, "thousands_separator")
    if not _PLAIN_NUMBER.fullmatch(compact):
        raise RowError("unparseable_number", repr(value))
    try:
        return Decimal(compact)
    except InvalidOperation as exc:  # pragma: no cover, regex guards this
        raise RowError("unparseable_number", repr(value)) from exc


def parse_date(value: object, fmt: str, fixes: list[str] | None = None) -> datetime:
    """Date only formats. The trade is placed at 00:00:00 UTC."""
    text = clean_text(value, fixes)
    try:
        day = datetime.strptime(text, fmt)
    except ValueError as exc:
        raise RowError("bad_date", repr(value)) from exc
    return day.replace(tzinfo=timezone.utc)


def parse_iso_timestamp(value: object, fixes: list[str] | None = None) -> datetime:
    """ISO 8601 with offset. A timestamp without offset is taken as UTC."""
    text = clean_text(value, fixes)
    try:
        moment = datetime.fromisoformat(text)
    except ValueError as exc:
        raise RowError("bad_date", repr(value)) from exc
    if moment.tzinfo is None:
        _note(fixes, "assumed_utc")
        moment = moment.replace(tzinfo=timezone.utc)
    return moment.astimezone(timezone.utc).replace(microsecond=0)


def require_positive(value: Decimal, reason: str) -> Decimal:
    if value <= 0:
        raise RowError(reason, str(value))
    return value

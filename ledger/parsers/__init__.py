"""Shared parsing helpers. Broker formats are described in ledger.brokers."""

from __future__ import annotations

import csv
from collections.abc import Iterator
from pathlib import Path

from ledger import normalize as n
from ledger.models import RowError, Trade

ENCODINGS = ("utf-8-sig", "cp1252")


def read_text(path: Path, fixes: list[str]) -> str:
    data = path.read_bytes()
    if data.startswith(b"\xef\xbb\xbf"):
        fixes.append("bom")
    for encoding in ENCODINGS:
        try:
            return data.decode(encoding)
        except UnicodeDecodeError:
            fixes.append(f"not_{encoding}")
    return data.decode("latin-1")  # never fails


class InputFormatError(ValueError):
    """The file as a whole cannot be read: empty, wrong columns, wrong JSON shape."""


def csv_rows(
    path: Path, delimiter: str, file_fixes: list[str], required: set[str] | None = None
) -> Iterator[tuple[int, str, dict[str, str] | RowError, list[str]]]:
    """Yield (physical line number, raw line, fields by lower case header, row fixes).

    Line 1 is the header. Blank lines are skipped but still counted.
    Lines are split on \n only (a trailing \r is dropped), so stray control characters
    inside a field cannot shift source_row.
    Missing trailing columns are padded with "", extra empty columns are dropped; both are fixes.
    A row with extra non empty columns cannot be mapped and yields RowError.
    """
    lines = [line.removesuffix("\r") for line in read_text(path, file_fixes).split("\n")]
    if not lines[0].strip():
        raise InputFormatError(f"{path.name}: empty file or blank header line")
    header = [h.strip().lower() for h in next(csv.reader([lines[0]], delimiter=delimiter))]
    missing = sorted((required or set()) - set(header))
    if missing:
        raise InputFormatError(f"{path.name}: missing columns {', '.join(missing)}")
    for number, line in enumerate(lines[1:], start=2):
        if not line.strip():
            continue
        row_fixes: list[str] = []
        values = next(csv.reader([line], delimiter=delimiter))
        while len(values) > len(header) and not values[-1].strip():
            values.pop()
            row_fixes.append("dropped_empty_column")
        if len(values) > len(header):
            yield number, line, RowError("unparseable_number", "too many columns"), row_fixes
            continue
        if len(values) < len(header):
            row_fixes.append("padded_missing_column")
            values += [""] * (len(header) - len(values))
        yield number, line, dict(zip(header, values, strict=True)), list(dict.fromkeys(row_fixes))


def build_trade(broker: str, source_file: str, source_row: int, raw: str, fixes: list[str], **fields) -> Trade:
    """Create a trade from already parsed fields and apply the sign rules."""
    trade = Trade(broker=broker, source_file=source_file, source_row=source_row, raw=raw, fixes=fixes, **fields)
    n.require_positive(trade.quantity, "non_positive_quantity")
    n.require_positive(trade.price, "non_positive_price")
    return trade

"""Broker parsers. Each returns (trades, anomalies) for one file."""

from __future__ import annotations

import csv
from collections.abc import Iterator
from pathlib import Path

from ledger.models import RowError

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


def csv_rows(path: Path, delimiter: str, file_fixes: list[str]) -> Iterator[tuple[int, str, dict[str, str] | RowError]]:
    """Yield (physical line number, raw line, fields by lower case header).

    Line 1 is the header. Blank lines are skipped but still counted.
    Missing trailing columns are padded with "", extra empty columns are dropped.
    A row with extra non empty columns cannot be mapped and yields RowError.
    """
    lines = read_text(path, file_fixes).splitlines()
    header = [h.strip().lower() for h in next(csv.reader([lines[0]], delimiter=delimiter))]
    for number, line in enumerate(lines[1:], start=2):
        if not line.strip():
            continue
        values = next(csv.reader([line], delimiter=delimiter))
        while len(values) > len(header) and not values[-1].strip():
            values.pop()
        if len(values) > len(header):
            yield number, line, RowError("unparseable_number", "too many columns")
            continue
        values += [""] * (len(header) - len(values))
        yield number, line, dict(zip(header, values, strict=False))

"""Generic CSV parser driven by a CsvBroker description."""

from __future__ import annotations

from decimal import Decimal
from pathlib import Path
from typing import TYPE_CHECKING

from ledger import normalize as n
from ledger.models import DEFAULT_OPTIONS, Anomaly, Options, RowError, Trade
from ledger.parsers import build_trade, csv_rows

if TYPE_CHECKING:
    from ledger.brokers import CsvBroker


def parse(
    spec: CsvBroker, path: Path, options: Options = DEFAULT_OPTIONS
) -> tuple[list[Trade], list[Anomaly], list[str]]:
    trades: list[Trade] = []
    anomalies: list[Anomaly] = []
    file_fixes: list[str] = []
    header = {name: column.strip().lower() for name, column in spec.columns.items()}
    comma = spec.decimal_comma
    for row_no, raw, fields, row_fixes in csv_rows(path, spec.delimiter, file_fixes, set(header.values())):
        try:
            if isinstance(fields, RowError):
                raise fields
            fixes: list[str] = list(row_fixes)

            def get(name: str, row: dict[str, str] = fields) -> str | None:
                return row.get(header[name]) if name in header else None

            trades.append(
                build_trade(
                    spec.code,
                    path.name,
                    row_no,
                    raw,
                    fixes,
                    executed_at=n.parse_date(get("date"), spec.date_format, fixes),
                    ticker=n.parse_ticker(get("ticker"), strip_suffix=spec.strip_suffix, fixes=fixes),
                    side=n.parse_side(get("side"), fixes),
                    quantity=n.parse_decimal(
                        get("quantity"), decimal_comma=comma, fixes=fixes, fix_letter_o=options.fix_letter_o
                    ),
                    price=n.parse_decimal(
                        get("price"), decimal_comma=comma, fixes=fixes, fix_letter_o=options.fix_letter_o
                    ),
                    currency=n.parse_currency(spec.currency or get("currency"), fixes),
                    fee=n.parse_decimal(
                        get("fee"),
                        decimal_comma=comma,
                        default=Decimal(0),
                        fixes=fixes,
                        fix_letter_o=options.fix_letter_o,
                    ),
                )
            )
        except RowError as err:
            anomalies.append(Anomaly(path.name, row_no, err.reason, raw))
    return trades, anomalies, file_fixes

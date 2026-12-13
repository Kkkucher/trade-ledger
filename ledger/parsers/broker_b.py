"""Broker B: EU CSV. ';' separated, DD.MM.YYYY, decimal comma, suffix tickers, fee column."""

from __future__ import annotations

from pathlib import Path

from ledger import normalize as n
from ledger.models import Anomaly, RowError, Trade
from ledger.parsers import csv_rows


def parse(path: Path) -> tuple[list[Trade], list[Anomaly], list[str]]:
    trades: list[Trade] = []
    anomalies: list[Anomaly] = []
    file_fixes: list[str] = []
    for row_no, raw, fields in csv_rows(path, ";", file_fixes):
        try:
            if isinstance(fields, RowError):
                raise fields
            fixes: list[str] = []
            trade = Trade(
                broker="B",
                source_file=path.name,
                source_row=row_no,
                raw=raw,
                executed_at=n.parse_date(fields.get("trade date"), "%d.%m.%Y", fixes),
                ticker=n.parse_ticker(fields.get("instrument"), strip_suffix=True, fixes=fixes),
                side=n.parse_side(fields.get("direction"), fixes),
                quantity=n.parse_decimal(fields.get("quantity"), decimal_comma=True, fixes=fixes),
                price=n.parse_decimal(fields.get("price"), decimal_comma=True, fixes=fixes),
                currency=n.parse_currency(fields.get("currency"), fixes),
                fee=n.parse_decimal(fields.get("fee"), decimal_comma=True, default=n.Decimal(0), fixes=fixes),
                fixes=fixes,
            )
            n.require_positive(trade.quantity, "non_positive_quantity")
            n.require_positive(trade.price, "non_positive_price")
            trades.append(trade)
        except RowError as err:
            anomalies.append(Anomaly(path.name, row_no, err.reason, raw))
    return trades, anomalies, file_fixes

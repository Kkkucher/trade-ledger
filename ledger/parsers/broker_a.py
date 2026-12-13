"""Broker A: US CSV. MM/DD/YYYY, USD, plain tickers, commission column."""

from __future__ import annotations

from pathlib import Path

from ledger import normalize as n
from ledger.models import Anomaly, RowError, Trade
from ledger.parsers import csv_rows


def parse(path: Path) -> tuple[list[Trade], list[Anomaly], list[str]]:
    trades: list[Trade] = []
    anomalies: list[Anomaly] = []
    file_fixes: list[str] = []
    for row_no, raw, fields in csv_rows(path, ",", file_fixes):
        try:
            if isinstance(fields, RowError):
                raise fields
            fixes: list[str] = []
            trade = Trade(
                broker="A",
                source_file=path.name,
                source_row=row_no,
                raw=raw,
                executed_at=n.parse_date(fields.get("date"), "%m/%d/%Y", fixes),
                ticker=n.parse_ticker(fields.get("symbol"), fixes=fixes),
                side=n.parse_side(fields.get("side"), fixes),
                quantity=n.parse_decimal(fields.get("quantity"), fixes=fixes),
                price=n.parse_decimal(fields.get("price"), fixes=fixes),
                currency="USD",
                fee=n.parse_decimal(fields.get("commission"), default=n.Decimal(0), fixes=fixes),
                fixes=fixes,
            )
            n.require_positive(trade.quantity, "non_positive_quantity")
            n.require_positive(trade.price, "non_positive_price")
            trades.append(trade)
        except RowError as err:
            anomalies.append(Anomaly(path.name, row_no, err.reason, raw))
    return trades, anomalies, file_fixes

"""Broker C: JSON orders with fills. Symbol, side and currency live on the order."""

from __future__ import annotations

import json
from decimal import Decimal
from pathlib import Path

from ledger import normalize as n
from ledger.models import Anomaly, RowError, Trade
from ledger.parsers import read_text


def parse(path: Path) -> tuple[list[Trade], list[Anomaly], list[str]]:
    trades: list[Trade] = []
    anomalies: list[Anomaly] = []
    file_fixes: list[str] = []
    text = read_text(path, file_fixes)
    # Decimal copy for math, plain copy so `raw` keeps numbers as written
    document = json.loads(text, parse_float=Decimal)
    plain = json.loads(text)
    fill_no = 0
    for order, plain_order in zip(document.get("orders", []), plain.get("orders", []), strict=False):
        for fill, plain_fill in zip(order.get("fills", []), plain_order.get("fills", []), strict=False):
            fill_no += 1
            raw = json.dumps(plain_fill, ensure_ascii=False, separators=(",", ":"))
            try:
                fixes: list[str] = []
                trade = Trade(
                    broker="C",
                    source_file=path.name,
                    source_row=fill_no,
                    raw=raw,
                    executed_at=n.parse_iso_timestamp(fill.get("executed_at"), fixes),
                    ticker=n.parse_ticker(order.get("symbol"), fixes=fixes),
                    side=n.parse_side(order.get("side"), fixes),
                    quantity=n.parse_decimal(fill.get("quantity"), fixes=fixes),
                    price=n.parse_decimal(fill.get("price"), fixes=fixes),
                    currency=n.parse_currency(order.get("currency"), fixes),
                    fee=n.parse_decimal(fill.get("fee"), default=Decimal(0), fixes=fixes),
                    fixes=fixes,
                )
                n.require_positive(trade.quantity, "non_positive_quantity")
                n.require_positive(trade.price, "non_positive_price")
                trades.append(trade)
            except RowError as err:
                anomalies.append(Anomaly(path.name, fill_no, err.reason, raw))
    return trades, anomalies, file_fixes

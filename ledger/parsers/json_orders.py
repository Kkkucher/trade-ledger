"""JSON export with orders and fills. source_row is the fill number across all orders."""

from __future__ import annotations

import json
from decimal import Decimal
from pathlib import Path
from typing import TYPE_CHECKING

from ledger import normalize as n
from ledger.models import DEFAULT_OPTIONS, Anomaly, Options, RowError, Trade
from ledger.parsers import InputFormatError, build_trade, read_text

if TYPE_CHECKING:
    from ledger.brokers import JsonOrdersBroker


def parse(
    spec: JsonOrdersBroker, path: Path, options: Options = DEFAULT_OPTIONS
) -> tuple[list[Trade], list[Anomaly], list[str]]:
    trades: list[Trade] = []
    anomalies: list[Anomaly] = []
    file_fixes: list[str] = []
    text = read_text(path, file_fixes)
    # Decimal copy for math, plain copy so `raw` keeps numbers as written
    document = json.loads(text, parse_float=Decimal)
    plain = json.loads(text)
    orders = document.get("orders") if isinstance(document, dict) else None
    if not isinstance(orders, list) or not all(
        isinstance(o, dict) and isinstance(o.get("fills", []), list) for o in orders
    ):
        raise InputFormatError(f"{path.name}: expected an object with a list of orders, each with a list of fills")
    fill_no = 0
    for order, plain_order in zip(document.get("orders", []), plain.get("orders", []), strict=True):
        for fill, plain_fill in zip(order.get("fills", []), plain_order.get("fills", []), strict=True):
            fill_no += 1
            raw = json.dumps(plain_fill, ensure_ascii=False, separators=(",", ":"))
            fixes: list[str] = []
            try:
                trades.append(
                    build_trade(
                        spec.code,
                        path.name,
                        fill_no,
                        raw,
                        fixes,
                        executed_at=n.parse_iso_timestamp(fill.get("executed_at"), fixes),
                        ticker=n.parse_ticker(order.get("symbol"), fixes=fixes),
                        side=n.parse_side(order.get("side"), fixes),
                        quantity=n.parse_decimal(fill.get("quantity"), fixes=fixes, fix_letter_o=options.fix_letter_o),
                        price=n.parse_decimal(fill.get("price"), fixes=fixes, fix_letter_o=options.fix_letter_o),
                        currency=n.parse_currency(order.get("currency"), fixes),
                        fee=n.parse_decimal(
                            fill.get("fee"), default=Decimal(0), fixes=fixes, fix_letter_o=options.fix_letter_o
                        ),
                    )
                )
            except RowError as err:
                anomalies.append(Anomaly(path.name, fill_no, err.reason, raw))
    return trades, anomalies, file_fixes

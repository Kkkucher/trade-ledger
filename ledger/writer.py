"""CSV output. The only place where numbers are rounded."""

from __future__ import annotations

import csv
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

from ledger.models import Anomaly, Fix, Trade
from ledger.pnl import TickerPnl

LEDGER_COLUMNS = (
    "trade_id,broker,executed_at_utc,ticker,side,quantity,price,currency,fee,"
    "price_usd,fee_usd,fx_rate,fx_date,source_file,source_row"
).split(",")
PNL_COLUMNS = "ticker,buys,sells,quantity_bought,quantity_sold,realized_pnl_usd,fees_usd,open_quantity".split(",")
ANOMALY_COLUMNS = ["source_file", "source_row", "reason", "raw"]
FIX_COLUMNS = ["source_file", "source_row", "fix", "raw"]


def plain(value: Decimal) -> str:
    """Unrounded, no exponent, no thousands separators."""
    return format(value, "f")


def fixed(value: Decimal, places: int) -> str:
    quantum = Decimal(1).scaleb(-places)
    result = value.quantize(quantum, rounding=ROUND_HALF_UP)
    if result == 0:
        result = abs(result)  # never "-0.00"
    return format(result, "f")


def _write(path: Path, header: list[str], rows) -> None:
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle, lineterminator="\n")
        writer.writerow(header)
        writer.writerows(rows)


def write_ledger(path: Path, trades: list[Trade]) -> None:
    _write(
        path,
        LEDGER_COLUMNS,
        (
            [
                t.trade_id,
                t.broker,
                t.executed_at.strftime("%Y-%m-%dT%H:%M:%SZ"),
                t.ticker,
                t.side,
                plain(t.quantity),
                plain(t.price),
                t.currency,
                plain(t.fee),
                fixed(t.price_usd, 4),
                fixed(t.fee_usd, 4),
                fixed(t.fx_rate, 6),
                t.fx_date.isoformat(),
                t.source_file,
                t.source_row,
            ]
            for t in trades
        ),
    )


def write_pnl(path: Path, books: list[TickerPnl]) -> None:
    _write(
        path,
        PNL_COLUMNS,
        (
            [
                b.ticker,
                b.buys,
                b.sells,
                plain(b.quantity_bought),
                plain(b.quantity_sold),
                fixed(b.realized_pnl_usd, 2),
                fixed(b.fees_usd, 2),
                plain(b.open_quantity),
            ]
            for b in books
        ),
    )


def write_anomalies(path: Path, anomalies: list[Anomaly]) -> None:
    _write(path, ANOMALY_COLUMNS, ([a.source_file, a.source_row, a.reason, a.raw] for a in anomalies))


def write_fixes(path: Path, fixes: list[Fix]) -> None:
    _write(path, FIX_COLUMNS, ([f.source_file, f.source_row, f.fix, f.raw] for f in fixes))

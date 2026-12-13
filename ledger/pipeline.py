"""Parse, validate, sort, dedupe, convert to USD, compute P&L, write."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from datetime import timedelta
from pathlib import Path

from ledger import fx, pnl, writer
from ledger.models import Anomaly, Trade
from ledger.parsers import broker_a, broker_b, broker_c

PARSERS = {"broker_a.csv": broker_a.parse, "broker_b.csv": broker_b.parse, "broker_c.json": broker_c.parse}

# "executed_at_utc within 1 s" is read as |dt| <= 1 s. Flip to False for strict < 1 s.
DUPLICATE_WINDOW = timedelta(seconds=1)
DUPLICATE_WINDOW_INCLUSIVE = True


@dataclass
class RunResult:
    ledger: list[Trade]
    books: list[pnl.TickerPnl]
    anomalies: list[Anomaly]
    fixes: Counter = field(default_factory=Counter)
    http_calls: int = 0


def is_close(a: Trade, b: Trade) -> bool:
    gap = abs(a.executed_at - b.executed_at)
    return gap <= DUPLICATE_WINDOW if DUPLICATE_WINDOW_INCLUSIVE else gap < DUPLICATE_WINDOW


def dedupe(trades: list[Trade]) -> tuple[list[Trade], list[Anomaly]]:
    """Keep the first trade in ledger order, log every later match as duplicate."""
    kept: list[Trade] = []
    dropped: list[Anomaly] = []
    seen: dict[tuple, list[Trade]] = {}
    for trade in trades:
        key = (trade.broker, trade.ticker, trade.side, trade.quantity, trade.price)
        twins = seen.setdefault(key, [])
        if any(is_close(trade, other) for other in twins):
            dropped.append(trade.anomaly("duplicate"))
            continue
        twins.append(trade)
        kept.append(trade)
    return kept, dropped


def parse_folder(folder: Path) -> tuple[list[Trade], list[Anomaly], Counter]:
    trades: list[Trade] = []
    anomalies: list[Anomaly] = []
    fixes: Counter = Counter()
    for name, parse in PARSERS.items():
        path = folder / name
        if not path.exists():
            raise FileNotFoundError(path)
        file_trades, file_anomalies, file_fixes = parse(path)
        trades += file_trades
        anomalies += file_anomalies
        fixes.update(f"{name}:{fix}" for fix in file_fixes)
        fixes.update(f"{name}:{fix}" for t in file_trades for fix in set(t.fixes))
    return trades, anomalies, fixes


def run(
    input_dir: Path,
    out_dir: Path,
    fx_cache: Path | None = None,
    fx_get=None,
    fx_file: Path | None = None,
) -> RunResult:
    trades, anomalies, fixes = parse_folder(input_dir)
    trades.sort(key=lambda t: t.sort_key)
    ledger, duplicates = dedupe(trades)
    anomalies += duplicates

    http_calls = 0
    if ledger:
        days = [t.executed_at.date() for t in ledger]
        if fx_file:
            table = fx.load_file(fx_file)
        else:
            kwargs = {"get": fx_get} if fx_get else {}
            currencies = {t.currency for t in ledger}
            table, http_calls = fx.load(min(days), max(days), currencies, fx_cache, **kwargs)
        for trade in ledger:
            trade.fx_rate, trade.fx_date = table.lookup(trade.currency, trade.executed_at.date())

    books, oversold = pnl.compute(ledger)
    anomalies += oversold
    anomalies.sort(key=lambda a: (a.source_file, a.source_row, a.reason))

    out_dir.mkdir(parents=True, exist_ok=True)
    writer.write_ledger(out_dir / "ledger.csv", ledger)
    writer.write_pnl(out_dir / "pnl.csv", books)
    writer.write_anomalies(out_dir / "anomalies.csv", anomalies)
    return RunResult(ledger, books, anomalies, fixes, http_calls)

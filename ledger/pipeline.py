"""Parse, validate, sort, dedupe, convert to USD, compute P&L, write."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from datetime import timedelta
from pathlib import Path

from ledger import fx, pnl, writer
from ledger.brokers import BROKERS
from ledger.models import DEFAULT_OPTIONS, Anomaly, Fix, Options, Trade

DUPLICATE_WINDOW = timedelta(seconds=1)


@dataclass
class RunResult:
    ledger: list[Trade]
    books: list[pnl.TickerPnl]
    anomalies: list[Anomaly]
    fixes: list[Fix] = field(default_factory=list)
    http_calls: int = 0

    @property
    def fix_counts(self) -> Counter:
        return Counter(f"{f.source_file}:{f.fix}" for f in self.fixes)


def is_close(a: Trade, b: Trade, inclusive: bool = True) -> bool:
    gap = abs(a.executed_at - b.executed_at)
    return gap <= DUPLICATE_WINDOW if inclusive else gap < DUPLICATE_WINDOW


def dedupe(trades: list[Trade], inclusive: bool = True) -> tuple[list[Trade], list[Anomaly]]:
    """Keep the first trade in ledger order, log every later match as duplicate."""
    kept: list[Trade] = []
    dropped: list[Anomaly] = []
    seen: dict[tuple, list[Trade]] = {}
    for trade in trades:
        key = (trade.broker, trade.ticker, trade.side, trade.quantity, trade.price)
        twins = seen.setdefault(key, [])
        if any(is_close(trade, other, inclusive) for other in twins):
            dropped.append(trade.anomaly("duplicate"))
            continue
        twins.append(trade)
        kept.append(trade)
    return kept, dropped


def parse_folder(folder: Path, options: Options = DEFAULT_OPTIONS) -> tuple[list[Trade], list[Anomaly], list[Fix]]:
    trades: list[Trade] = []
    anomalies: list[Anomaly] = []
    fixes: list[Fix] = []
    for broker in BROKERS:
        name = broker.filename
        path = folder / name
        if not path.exists():
            raise FileNotFoundError(path)
        file_trades, file_anomalies, file_fixes = broker.parse(path, options)
        trades += file_trades
        anomalies += file_anomalies
        fixes += [Fix(name, 0, fix, "") for fix in file_fixes]
        fixes += [Fix(name, t.source_row, fix, t.raw) for t in file_trades for fix in dict.fromkeys(t.fixes)]
    return trades, anomalies, fixes


def run(
    input_dir: Path,
    out_dir: Path,
    fx_cache: Path | None = None,
    fx_get=None,
    fx_file: Path | None = None,
    options: Options = DEFAULT_OPTIONS,
    audit_dir: Path | None = None,
) -> RunResult:
    """Write the three task files to out_dir; with audit_dir also write normalizations.csv there."""
    trades, anomalies, fixes = parse_folder(input_dir, options)
    trades.sort(key=lambda t: t.sort_key)
    ledger, duplicates = dedupe(trades, options.dup_window_inclusive)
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
    if audit_dir:
        audit_dir.mkdir(parents=True, exist_ok=True)
        writer.write_fixes(audit_dir / "normalizations.csv", fixes)
    return RunResult(ledger, books, anomalies, fixes, http_calls)

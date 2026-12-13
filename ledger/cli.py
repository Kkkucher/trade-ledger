"""python -m ledger --input data/ --out output/"""

from __future__ import annotations

import argparse
import sys
from collections import Counter
from pathlib import Path

from ledger import pipeline
from ledger.models import Options


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="ledger", description=__doc__)
    parser.add_argument("--input", required=True, type=Path, help="folder with the broker exports")
    parser.add_argument("--out", required=True, type=Path, help="folder for ledger.csv, pnl.csv, anomalies.csv")
    parser.add_argument("--audit-dir", type=Path, help="also write normalizations.csv (every fixed and kept row) here")
    parser.add_argument("--fx-cache", type=Path, default=Path(".fx_cache"), help="FX cache folder")
    parser.add_argument("--fx-file", type=Path, help="use rates from this saved ECB response, no network")
    parser.add_argument(
        "--strict-dup-window", action="store_true", help="duplicates only if less than 1 s apart (default: up to 1 s)"
    )
    parser.add_argument("--fix-letter-o", action="store_true", help='read "1O" as 10 instead of rejecting the row')
    parser.add_argument("--no-fx-cache", action="store_true", help="always call the FX API")
    args = parser.parse_args(argv)

    try:
        result = pipeline.run(
            args.input,
            args.out,
            fx_cache=None if args.no_fx_cache else args.fx_cache,
            fx_file=args.fx_file,
            audit_dir=args.audit_dir,
            options=Options(dup_window_inclusive=not args.strict_dup_window, fix_letter_o=args.fix_letter_o),
        )
    except (OSError, ValueError, pipeline.fx.FxError) as err:  # ValueError covers bad JSON and InputFormatError
        print(f"error: {err}", file=sys.stderr)
        return 1

    reasons = Counter(a.reason for a in result.anomalies)
    print(f"ledger: {len(result.ledger)} trades, {len(result.books)} tickers, FX HTTP calls: {result.http_calls}")
    print(f"anomalies: {len(result.anomalies)} " + ", ".join(f"{k}={v}" for k, v in sorted(reasons.items())))
    stale = [t.trade_id for t in result.ledger if t.currency != "USD" and t.fx_date != t.executed_at.date()]
    if stale:
        print(f"fx: {len(stale)} trades priced with an earlier ECB fixing (weekend or holiday): {', '.join(stale)}")
    if result.fixes:
        counts = ", ".join(f"{k}={v}" for k, v in sorted(result.fix_counts.items()))
        where = f"see {args.audit_dir}/normalizations.csv" if args.audit_dir else "--audit-dir writes the full list"
        print(f"normalized (kept, {where}): {counts}")
    print(f"written to {args.out}/")
    return 0

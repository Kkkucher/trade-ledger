# AGENTS.md

Working notes for anyone (human or agent) changing this repo.

## Goal

CLI `python -m ledger --input data/ --out output/` merges three broker exports into `ledger.csv`, `pnl.csv` and `anomalies.csv`.

## Layout

```
ledger/
  cli.py          argument parsing, run summary
  models.py       Trade, Anomaly, reason codes
  normalize.py    shared parsers: side, ticker, numbers (US and EU), dates
  parsers/
    broker_a.py   US CSV
    broker_b.py   EU CSV (;, decimal comma, suffix tickers)
    broker_c.py   JSON orders with fills
  fx.py           Frankfurter (ECB) rates: one range call, file cache, fallback to earlier date
  pipeline.py     validate, sort, dedupe, convert, write
  pnl.py          FIFO per ticker across brokers
  writer.py       CSV output and rounding
tests/            pytest, no network
data/             provided input, do not edit
output/           generated, committed
```

## Rules

* Python 3.11+, stdlib only at runtime. `pytest` for tests.
* Money and quantities are `Decimal`. Never `float`. Round only in `writer.py`.
* Reason codes are a closed set, see `models.REASONS`. Do not invent new ones.
* Recoverable format noise (BOM, stray spaces, case, thousands separators, extra empty columns) is normalized and the row is kept. It is counted in the run summary, not in anomalies.
* Tests never hit the network. FX is injected as a dict of rates.
* At most one HTTP call per run. Rates are cached in `.fx_cache/`.

## Commands

```
python -m venv .venv && .venv/bin/pip install -e '.[dev]'
.venv/bin/python -m ledger --input data/ --out output/
.venv/bin/pytest -q
```

## Git

* Small commits, one step each, imperative subject line.
* No AI attribution trailers in commits, no assistant config files in the tree.
* Regenerate and commit `output/` whenever parsing or P&L logic changes.

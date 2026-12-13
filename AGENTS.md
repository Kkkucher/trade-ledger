# AGENTS.md

Working notes for anyone (human or agent) changing this repo.

## Goal

CLI `python -m ledger --input data/ --out output/` merges three broker exports into `ledger.csv`, `pnl.csv` and `anomalies.csv`.

## Layout

```
ledger/
  cli.py          argument parsing, run summary
  models.py       Trade, Anomaly, Fix, Options, reason codes
  brokers.py      broker registry: one CsvBroker or JsonOrdersBroker entry per export
  normalize.py    shared field parsers: side, ticker, numbers (US and EU), dates
  parsers/
    csv_broker.py   generic CSV parser driven by a CsvBroker entry
    json_orders.py  JSON orders with fills
  fx.py           Frankfurter (ECB) rates: one range call or saved file, fallback to earlier date
  pipeline.py     validate, sort, dedupe, convert, write
  pnl.py          FIFO per ticker across brokers
  writer.py       CSV output and rounding
tests/            pytest, no network; test_end_to_end.py is the golden test for output/
data/             provided input, do not edit
rates/            saved ECB response used to build output/
output/           generated, committed, exactly ledger.csv, pnl.csv, anomalies.csv
audit/            generated normalizations.csv, committed
.github/workflows CI: lint, tests on 3.11 to 3.13, output reproducibility
```

## Rules

* Python 3.11+, stdlib only at runtime. `pytest` for tests.
* Money and quantities are `Decimal`. Never `float`. Round only in `writer.py`.
* Reason codes are a closed set, see `models.REASONS`. Do not invent new ones.
* Recoverable format noise (BOM, stray spaces, case, thousands separators, extra empty columns) is normalized and the row is kept. Fixes never go to anomalies; `--audit-dir` writes them to `normalizations.csv`.
* `output/` holds exactly the three task files. Anything extra goes elsewhere (`audit/`).
* A new CSV broker is a `CsvBroker` entry in `brokers.py` plus a test, not a new parser.
* Behavior that the task leaves open is a field in `Options` with a CLI flag; defaults follow the task text.
* Tests never hit the network. FX is injected as a dict of rates.
* At most one HTTP call per run. Rates are cached in `.fx_cache/`.

## Commands

```
python3 -m venv .venv && .venv/bin/pip install -e '.[dev]' && .venv/bin/pre-commit install
make check       # lint and tests, must pass before every commit
make reproduce   # rebuild output/ and audit/ from rates/, fail on any difference
make run         # live rates
```

## Git

* `main` is always green and protected (PR and green checks, owner bypass). Work happens on a branch, goes through a PR and is merged once CI is green, by fast-forward when possible so `main` gets the commits CI tested.
* Small commits, one step each. Imperative subject line, body says what the change gives.
* Releases are annotated tags `vX.Y.Z` on `main` with a GitHub release.
* Never skip hooks. No AI attribution trailers in commits, no assistant config files in the tree.
* When parsing, FX or P&L changes, regenerate and commit `output/` in the same PR.

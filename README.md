# trade-ledger
CLI that merges three messy broker exports into one USD ledger with FIFO realized P&L and a report of every data problem.

```
python3 -m venv .venv && .venv/bin/pip install -e '.[dev]'   # Python 3.11+
.venv/bin/python -m ledger --input data/ --out output/       # live ECB rates, one HTTP call
make reproduce                                               # offline, saved rates, checks output/
make check                                                   # lint and tests
```
Writes `ledger.csv`, `pnl.csv` and `anomalies.csv` to `output/`. Assumptions: NOTES.md. Changes after v0.1.0: UPGRADE.md.

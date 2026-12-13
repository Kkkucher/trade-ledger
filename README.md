# trade-ledger

CLI that merges three messy broker exports into one USD ledger with FIFO realized P&L and a report of every data problem.

```
python3 -m venv .venv && .venv/bin/pip install -e '.[dev]'   # Python 3.11+
.venv/bin/python -m ledger --input data/ --out output/
.venv/bin/pytest -q
```

Output: `output/ledger.csv`, `output/pnl.csv`, `output/anomalies.csv`. Details in NOTES.md.

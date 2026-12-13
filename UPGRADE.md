# Upgrade after v0.1.0

[`v0.1.0`](https://github.com/Kkkucher/trade-ledger/releases/tag/v0.1.0) is the base implementation, the answer to the task within the time box. Everything below was added on top of it in pull requests: each was opened with green CI and then merged into `main` locally, by a merge commit for #1 and by fast-forward for the rest, so `main` holds exactly the commits CI tested. The three task files in `output/` are byte for byte the same as in v0.1.0.

Full diff: [v0.1.0...main](https://github.com/Kkkucher/trade-ledger/compare/v0.1.0...main). Pull requests: [#1](https://github.com/Kkkucher/trade-ledger/pull/1) (release [`v0.2.0`](https://github.com/Kkkucher/trade-ledger/releases/tag/v0.2.0)), [#2](https://github.com/Kkkucher/trade-ledger/pull/2), [#3](https://github.com/Kkkucher/trade-ledger/pull/3), [#4](https://github.com/Kkkucher/trade-ledger/pull/4).

## What was added and why

| Change | Why | Where |
|---|---|---|
| CI on Python 3.11, 3.12, 3.13, ruff, pre-commit, `make check` | every change is linted and tested the same way locally and on GitHub; `main` is protected: pull request and green checks are required, with an owner bypass | [`.github/workflows/ci.yml`](.github/workflows/ci.yml), [`Makefile`](Makefile), commits [b522ae5](https://github.com/Kkkucher/trade-ledger/commit/b522ae5), [748e29b](https://github.com/Kkkucher/trade-ledger/commit/748e29b), [0a8dbd8](https://github.com/Kkkucher/trade-ledger/commit/0a8dbd8) |
| Saved ECB rates and `--fx-file` | `output/` can be rebuilt offline with the same rates on any day | [`rates/`](rates/), commit [ef84ade](https://github.com/Kkkucher/trade-ledger/commit/ef84ade) |
| Golden test and reproduce job | committed results can never drift from the code | [`tests/test_end_to_end.py`](tests/test_end_to_end.py), commit [79c9859](https://github.com/Kkkucher/trade-ledger/commit/79c9859) |
| Broker descriptions instead of one parser per file | a new CSV broker is a config entry plus a test | [`ledger/brokers.py`](ledger/brokers.py), commit [64b9b9f](https://github.com/Kkkucher/trade-ledger/commit/64b9b9f) |
| Thousands groups must have 3 digits | `0,72` in a US file used to become 72 without any warning | [`ledger/normalize.py`](ledger/normalize.py), commit [2bba2cf](https://github.com/Kkkucher/trade-ledger/commit/2bba2cf) |
| Audit log of every fixed row | each silent fix (BOM, spaces, case, separators) can be checked row by row | [`audit/normalizations.csv`](audit/normalizations.csv), commits [b583669](https://github.com/Kkkucher/trade-ledger/commit/b583669), [a223164](https://github.com/Kkkucher/trade-ledger/commit/a223164) |
| `--strict-dup-window`, `--fix-letter-o` | the two points the task leaves open can be switched without code changes | [`ledger/models.py`](ledger/models.py) `Options`, commit [4c283e5](https://github.com/Kkkucher/trade-ledger/commit/4c283e5) |
| Property tests for FIFO | random trade sequences are checked against a one share at a time oracle; swapping FIFO for LIFO fails them | [`tests/test_fifo_properties.py`](tests/test_fifo_properties.py), commit [e5ec301](https://github.com/Kkkucher/trade-ledger/commit/e5ec301) |
| Fixes from an independent review | leading zero groups (`0,725`), NaN in JSON, renamed columns, empty or malformed files, control characters shifting rows and a fragile FX cache no longer slip through or crash the run | PR [#4](https://github.com/Kkkucher/trade-ledger/pull/4) |
| AGENTS.md | one place with layout, rules and the branch, PR and release flow | [`AGENTS.md`](AGENTS.md) |

## The audit log

`normalizations.csv` is not part of the task output, so it is not in `output/`. It is written only on request:

```
python -m ledger --input data/ --out output/ --audit-dir audit/
```

Columns: `source_file,source_row,fix,raw`. Row 0 means the whole file (for example a BOM). The copy for the provided data is in [`audit/normalizations.csv`](audit/normalizations.csv) and is checked by CI like `output/`.

## Time

About 30 minutes for the base implementation and about 30 minutes for this upgrade.

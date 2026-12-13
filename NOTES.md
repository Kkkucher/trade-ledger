# Notes

## Assumptions the data forced

* **Duplicate window.** "Within 1 s" is read as `|dt| <= 1 s`. This matters for broker C fills 6, 7, 9, 10 (`C-1003-1` at 12:49:02 and 12:49:03): inclusive gives 3 duplicates, strict `< 1 s` gives 2 and AZN gets 10 more shares. `--strict-dup-window` applies the strict reading. Note that with the strict reading fill 10 is kept and fill 9 is the duplicate, because the spec orders trade_id as plain strings and `C-10` sorts before `C-9`. Worth confirming with the client.
* **Which duplicate is first.** First in ledger order (executed_at_utc, then trade_id). Validation runs before deduplication, so an invalid row is never the kept twin. Duplicates are matched within one broker only.
* **Negative or zero price.** Rejected as `non_positive_price`, as the spec says. For cash equities a price at or below zero cannot happen, so `-5` in broker B row 15 is a data error. Futures, spreads and some commodities can trade below zero; supporting them would need a per instrument rule.
* **Recoverable format noise is fixed, not dropped.** BOM, stray spaces, lower case tickers, exchange suffixes, space or dot thousands separators, missing trailing columns, extra empty columns. The row stays in the ledger and every fix is written to `output/normalizations.csv` with its row and raw text (the anomaly reasons are a closed list, so fixes do not go to `anomalies.csv`). Row 0 there means the whole file. This fourth file is an addition to the three the task asks for.
* **Not fixed by default.** Quantity `"1O"` (letter O) in broker C fill 19 looks like `10`, but guessing a quantity changes P&L, so it is `unparseable_number`. `--fix-letter-o` reads it as 10 and logs the fix. A row with more non empty columns than the header is also `unparseable_number`.
* **Thousands groups must have 3 digits.** `1 179,46` and `1,179.46` are accepted; `0,72` in a US file is rejected instead of silently becoming 72. In an EU file `1.179` means 1179, while `237.24` (no comma, two decimals) is read as a decimal point and logged.
* **Missing fee** is 0. A timestamp without offset would be taken as UTC (none in this data).
* **Side words.** BUY, B, buy, Buy map to BUY; SELL, S, sell, Sell map to SELL. Anything else (`hold`) is `bad_side`.
* **Tickers.** Broker B suffix after the last dot is dropped (`AAPL.US` becomes `AAPL`), so AAPL bought at A in USD and sold at B in EUR is one FIFO book.
* **One reason per row.** If a row has several problems, the first in column order wins (date, ticker, side, numbers, currency, sign).
* **Rounding** is half up, only when writing. Quantities, prices and fees in trade currency are written unrounded.
* **Anomalies** are sorted by source_file, source_row. Blank lines are skipped silently but still counted in source_row.

## FX and where rates can disagree

* Rates are requested with base EUR, the way the ECB publishes them, and USD per unit is derived locally (`USD/EUR` divided by `X/EUR`). Asking Frankfurter for base USD gives rebased numbers that differ by up to 0.11 bp on this data (PLN, 2026-04-02), enough to move the 6th decimal of `fx_rate`.
* The ECB has no fixing on weekends and TARGET holidays. Two trades fall back to an earlier date: B row 5 on Easter Monday 2026-04-06 uses Thursday 2026-04-02 (Good Friday is also closed), B row 9 on Saturday 2026-04-11 uses Friday 2026-04-10. The run prints these trades. A gap longer than 7 days stops the run instead of silently using a stale rate.
* UTC date decides the rate: broker C fill 34 at `2026-05-05T00:40+02:00` is 2026-05-04 in UTC and uses that day's fixing.
* Date only trades sit at 00:00 UTC but use the fixing published at 14:15 CET the same day. This is what the spec asks for; it is not the rate the broker actually applied.
* Sanity check: AAPL sold at B in EUR, converted, lands within a few percent of AAPL prices at A on nearby days, which is ordinary price movement. No sign of a wrong rate or inverted pair.
* One HTTP call per run for the whole date range, cached in `.fx_cache/`. Tests never touch the network.
* `rates/` holds the exact API response used for `output/`. `--fx-file` runs from it offline, so the result does not depend on the day or on the API being up.

## Quality gates

* `make check`: ruff lint, ruff format and pytest. The same runs in pre-commit and in GitHub Actions on Python 3.11, 3.12 and 3.13.
* `make reproduce` and the CI `reproduce` job rebuild `output/` from the saved rates and fail if anything differs or a new file appears.
* A golden test compares the generated files with the committed `output/` byte for byte.
* Property tests (hypothesis) run FIFO on hundreds of random trade sequences and compare it with a one share at a time oracle. They also check that open quantity never goes negative, that moving trades between brokers or splitting a trade into fills does not change P&L, and that a flat price leaves only fees. Swapping FIFO for LIFO makes them fail.

## Versions

* `v0.1.0`, base implementation: the result within the time box.
* `v0.2.0`: CI, reproducible output, declarative broker descriptions, normalization log, stricter number parsing, switches for the open questions. Default output for the provided data is identical to v0.1.0 apart from the new `normalizations.csv`.

## What I would do next

* Confirm the open points above with the client (1 s window, `"1O"`) and flip the defaults if needed.
* Price sanity warnings, such as a price far from the ticker median, in the run summary.
* Unrealized P&L and a per broker breakdown.

## Time spent

About 1 hour in total.

* Main task (v0.1.0): about 30 minutes, most of it reading the data and checking edge cases.
* Improvements (v0.2.0 and the property tests): about 30 minutes.

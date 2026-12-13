# Notes

## Assumptions the data forced

* **Duplicate window.** "Within 1 s" is read as `|dt| <= 1 s`. This matters for broker C fills 6, 7, 9, 10 (`C-1003-1` at 12:49:02 and 12:49:03): inclusive gives 3 duplicates, strict `< 1 s` gives 2 and AZN gets 10 more shares. `--strict-dup-window` applies the strict reading. Note that with the strict reading fill 10 is kept and fill 9 is the duplicate, because the spec orders trade_id as plain strings and `C-10` sorts before `C-9`. The data itself supports the inclusive reading: fills 9 and 10 carry the same fill_id `C-1003-1` as fills 6 and 7, and `C-1003-4` and `C-1003-5` do not exist, so they are resent copies.
* **Which duplicate is first.** First in ledger order (executed_at_utc, then trade_id). Validation runs before deduplication, so an invalid row is never the kept twin. Duplicates are matched within one broker only.
* **Negative or zero price.** Rejected as `non_positive_price`, as the spec says. For cash equities a price at or below zero cannot happen, so `-5` in broker B row 15 is a data error. Futures, spreads and some commodities can trade below zero; supporting them would need a per instrument rule.
* **Recoverable format noise is fixed, not dropped.** BOM, stray spaces, lower case tickers, exchange suffixes, space or dot thousands separators, missing trailing columns, extra empty columns. The row stays in the ledger and every fix is counted in the run summary (the anomaly reasons are a closed list, so fixes do not go to `anomalies.csv`). With `--audit-dir` the full list goes to `normalizations.csv`, kept outside `output/` so that folder holds exactly the three task files. See UPGRADE.md.
* **Not fixed by default.** Quantity `"1O"` (letter O) in broker C fill 19 looks like `10`, and its fee 1.58 equals that of fill 18 (10 shares at the same 395.61), so 10 is almost certainly meant. The task still lists `unparseable_number` for such values, so the default rejects it; `--fix-letter-o` reads it as 10 and logs the fix. A row with more non empty columns than the header is also `unparseable_number`.
* **Thousands groups must have 3 digits.** `1 179,46` and `1,179.46` are accepted; `0,72` or `0,725` in a US file is rejected instead of silently becoming 72 or 725, and NaN or Infinity in JSON is `unparseable_number` too. In an EU file `1.179` means 1179, while `237.24` (no comma, two decimals) is read as a decimal point and logged.
* **Missing fee** is 0. A timestamp without offset would be taken as UTC (none in this data).
* **Side words.** BUY, B, BOUGHT, PURCHASE map to BUY and SELL, S, SOLD, SALE map to SELL, in any case and with spaces trimmed. Anything else (`hold`) is `bad_side`.
* **Tickers.** Broker B suffix after the last dot is dropped (`AAPL.US` becomes `AAPL`), so AAPL bought at A in USD and sold at B in EUR is one FIFO book.
* **One reason per row.** If a row has several problems, the first in column order wins (date, ticker, side, numbers, currency, sign).
* **Rounding** is half up, only when writing. Half even would change exactly one cell: `B-24` fee_usd is 2.93725 and is written as 2.9373. Quantities, prices and fees in trade currency are written unrounded.
* **Anomalies** are sorted by source_file, source_row. Blank lines are skipped silently but still counted in source_row.
* **Broken files stop the run** with a one line error: an empty CSV, a missing or renamed column, a JSON file without a list of orders. Guessing there would zero every fee or drop every row silently.

## FX and where rates can disagree

* Rates are requested with base EUR, the way the ECB publishes them, and USD per unit is derived locally (`USD/EUR` divided by `X/EUR`). Asking Frankfurter for base USD gives rebased numbers that differ by up to 0.11 bp on this data (PLN). That moves the 6th decimal of `fx_rate` on 66 of 70 non USD rows and `price_usd` by at most $0.0075.
* The ECB has no fixing on weekends and TARGET holidays. Two trades fall back to an earlier date: B row 5 on Easter Monday 2026-04-06 uses Thursday 2026-04-02 (Good Friday is also closed), B row 9 on Saturday 2026-04-11 uses Friday 2026-04-10. The run prints these trades. A gap longer than 7 days stops the run instead of silently using a stale rate.
* UTC date decides the rate: broker C fill 34 at `2026-05-05T00:40+02:00` is 2026-05-04 in UTC and uses that day's fixing.
* Date only trades sit at 00:00 UTC but use the fixing published at 14:15 CET the same day. This is what the spec asks for; it is not the rate the broker actually applied.
* Sanity check: AAPL sold at B in EUR, converted, lands within a few percent of AAPL prices at A on nearby days, which is ordinary price movement. No sign of a wrong rate or inverted pair.
* One HTTP call per run for the whole date range, cached in `.fx_cache/`. The response is validated before it is cached and written atomically. Tests never touch the network.
* `rates/` holds the exact API response used for `output/`. `--fx-file` runs from it offline, so the result does not depend on the day or on the API being up.

## Quality gates

* `make check`: ruff lint, ruff format and pytest. The same runs in pre-commit and in GitHub Actions on Python 3.11, 3.12 and 3.13.
* `make reproduce` and the CI `reproduce` job rebuild `output/` from the saved rates and fail if anything differs or a new file appears.
* A golden test compares the generated files with the committed `output/` byte for byte.
* Property tests (hypothesis) run FIFO on hundreds of random trade sequences and compare it with a one share at a time oracle. They also check that open quantity never goes negative, that a ticker's book does not depend on other tickers, that splitting a trade into fills does not change P&L, and that a flat price leaves only fees. Swapping FIFO for LIFO makes them fail.

## Versions

* `v0.1.0`, base implementation: the result within the time box.
* `v0.2.0`: CI, reproducible output, declarative broker descriptions, normalization log, stricter number parsing, switches for the open questions. The three task files are identical to v0.1.0. Details and links: UPGRADE.md.
* After v0.2.0: property tests, audit log moved out of `output/`, fixes from an independent review (PR #4).

## What I would do next

* Confirm the two open points with the client and flip the defaults if needed; the data already points to an inclusive window and to 10 for `"1O"`.
* Price sanity warnings, such as a price far from the ticker median, in the run summary.
* Unrealized P&L and a per broker breakdown.

## How it was built

* Written with an AI coding assistant, as the task allows. I set the plan, made the judgment calls listed above and reviewed each change.
* That explains the pace of the history: commits a few seconds apart are consecutive steps committed one after another, not edited timestamps.
* Before submitting, a separate review pass re-implemented the task from its text without reading this code and got byte for byte the same three output files. Its findings are fixed in PR #4.

## Time spent

About 1 hour in total.

* Main task (v0.1.0): about 30 minutes, most of it reading the data and checking edge cases.
* Improvements (v0.2.0 and the property tests): about 30 minutes.

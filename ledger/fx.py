"""ECB reference rates from Frankfurter.

One range request per run, cached on disk. Rates are requested with base EUR,
which is how the ECB publishes them, and USD per unit is derived locally:
    EUR -> USD/EUR
    X   -> (USD/EUR) / (X/EUR)
This avoids the extra rounding Frankfurter applies when it rebases to USD.
"""

from __future__ import annotations

import bisect
import json
import urllib.request
from collections.abc import Callable
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path

API = "https://api.frankfurter.dev/v1"
LOOKBACK_DAYS = 7  # longest ECB gap is the Easter weekend (4 days)


class FxError(RuntimeError):
    pass


class FxTable:
    """USD per 1 unit of currency, by publication date."""

    def __init__(self, usd_per_unit: dict[date, dict[str, Decimal]]):
        self._by_currency: dict[str, tuple[list[date], list[Decimal]]] = {}
        for day in sorted(usd_per_unit):
            for currency, rate in usd_per_unit[day].items():
                days, rates = self._by_currency.setdefault(currency, ([], []))
                days.append(day)
                rates.append(rate)

    def lookup(self, currency: str, day: date) -> tuple[Decimal, date]:
        """Rate published on `day`, else on the latest earlier date."""
        if currency == "USD":
            return Decimal(1), day
        days, rates = self._by_currency.get(currency, ([], []))
        i = bisect.bisect_right(days, day) - 1
        if i < 0 or (day - days[i]).days > LOOKBACK_DAYS:
            raise FxError(f"no {currency} rate on or up to {LOOKBACK_DAYS} days before {day}")
        return rates[i], days[i]

    @classmethod
    def from_ecb(cls, payload: dict) -> FxTable:
        if payload.get("base") != "EUR":
            raise FxError(f"expected base EUR, got {payload.get('base')!r}")
        table: dict[date, dict[str, Decimal]] = {}
        for day, quotes in payload["rates"].items():
            quotes = {k: Decimal(str(v)) for k, v in quotes.items()}
            usd = quotes.get("USD")
            if not usd:
                continue
            row = {"EUR": usd}
            for currency, per_eur in quotes.items():
                if currency != "USD" and per_eur:
                    row[currency] = usd / per_eur
            table[date.fromisoformat(day)] = row
        return cls(table)


def load_file(path: Path) -> FxTable:
    """Rates saved from an earlier API response (the cache format). No network."""
    return FxTable.from_ecb(json.loads(path.read_text()))


def _http_get(url: str) -> dict:
    request = urllib.request.Request(url, headers={"User-Agent": "trade-ledger/0.1"})
    with urllib.request.urlopen(request, timeout=30) as response:
        return json.load(response)


def load(
    first: date,
    last: date,
    currencies: set[str],
    cache_dir: Path | None,
    get: Callable[[str], dict] = _http_get,
) -> tuple[FxTable, int]:
    """Return the table and the number of HTTP calls made (0 or 1)."""
    start = first - timedelta(days=LOOKBACK_DAYS)
    symbols = sorted((currencies | {"USD"}) - {"EUR"})
    url = f"{API}/{start}..{last}?base=EUR&symbols={','.join(symbols)}"
    cache = cache_dir / f"ecb_{start}_{last}_{'-'.join(symbols)}.json" if cache_dir else None
    if cache and cache.exists():
        try:
            return FxTable.from_ecb(json.loads(cache.read_text())), 0
        except (ValueError, KeyError, TypeError, AttributeError):
            cache.unlink()  # unreadable cache: fetch again instead of failing every run
    payload = get(url)
    try:
        table = FxTable.from_ecb(payload)  # validate before anything is cached
    except (KeyError, TypeError, AttributeError) as exc:
        raise FxError(f"unexpected FX API response: {exc!r}") from exc
    if cache:
        # ECB fixings for past dates never change, so the cache needs no expiry.
        cache.parent.mkdir(parents=True, exist_ok=True)
        partial = cache.with_suffix(".tmp")
        partial.write_text(json.dumps(payload, indent=1, sort_keys=True))
        partial.replace(cache)  # atomic: a crash never leaves a half written cache
    return table, 1

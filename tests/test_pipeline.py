import json
from datetime import date
from decimal import Decimal

import pytest

from ledger import fx, writer
from ledger.pipeline import dedupe
from tests.helpers import trade


def test_duplicates_within_one_second_keep_first():
    kept, dropped = dedupe(
        [
            trade(6, "BUY", 10, "104.98", seconds=0),
            trade(7, "BUY", 10, "104.98", seconds=0),
            trade(8, "BUY", 15, "104.98", seconds=0),
            trade(9, "BUY", 10, "104.98", seconds=1),
            trade(10, "BUY", 10, "104.98", seconds=2),
        ]
    )
    assert [t.source_row for t in kept] == [6, 8, 10]
    assert [(a.source_row, a.reason) for a in dropped] == [(7, "duplicate"), (9, "duplicate")]


def test_same_trade_at_other_broker_is_not_duplicate():
    kept, dropped = dedupe([trade(1, "BUY", 1, 1, broker="A"), trade(1, "BUY", 1, 1, broker="B")])
    assert len(kept) == 2 and dropped == []


ECB = {
    "base": "EUR",
    "rates": {
        "2026-04-02": {"USD": 1.1525, "PLN": 4.2855},
        "2026-04-07": {"USD": 1.1557, "PLN": 4.2753},
    },
}


def test_fx_cross_rate_and_holiday_fallback():
    table = fx.FxTable.from_ecb(ECB)
    rate, used = table.lookup("PLN", date(2026, 4, 6))  # Easter Monday, no fixing since Thursday
    assert used == date(2026, 4, 2)
    assert rate == Decimal("1.1525") / Decimal("4.2855")
    assert table.lookup("EUR", date(2026, 4, 7)) == (Decimal("1.1557"), date(2026, 4, 7))
    assert table.lookup("USD", date(2026, 4, 5)) == (Decimal(1), date(2026, 4, 5))


def test_fx_refuses_stale_or_missing_rate():
    table = fx.FxTable.from_ecb(ECB)
    with pytest.raises(fx.FxError):
        table.lookup("PLN", date(2026, 4, 1))
    with pytest.raises(fx.FxError):
        table.lookup("PLN", date(2026, 4, 30))


def test_fx_load_makes_one_call_then_uses_cache(tmp_path):
    calls = []
    get = lambda url: calls.append(url) or ECB  # noqa: E731
    _, n1 = fx.load(date(2026, 4, 2), date(2026, 4, 7), {"PLN"}, tmp_path, get=get)
    _, n2 = fx.load(date(2026, 4, 2), date(2026, 4, 7), {"PLN"}, tmp_path, get=get)
    assert (n1, n2, len(calls)) == (1, 0, 1)
    assert "base=EUR" in calls[0] and "symbols=PLN,USD" in calls[0]


@pytest.mark.parametrize("value,places,text", [("1.23455", 4, "1.2346"), ("-0.001", 2, "0.00"), ("1", 6, "1.000000")])
def test_rounding(value, places, text):
    assert writer.fixed(Decimal(value), places) == text


def test_fx_load_file_reads_saved_response(tmp_path):
    path = tmp_path / "rates.json"
    path.write_text(json.dumps(ECB))
    assert fx.load_file(path).lookup("EUR", date(2026, 4, 3)) == (Decimal("1.1525"), date(2026, 4, 2))


def test_strict_window_keeps_trades_exactly_one_second_apart():
    trades = [trade(6, "BUY", 10, "104.98", seconds=0), trade(9, "BUY", 10, "104.98", seconds=1)]
    kept, dropped = dedupe(trades, inclusive=False)
    assert [t.source_row for t in kept] == [6, 9] and dropped == []


def test_bad_api_response_is_not_cached(tmp_path):
    with pytest.raises(fx.FxError):
        fx.load(date(2026, 4, 2), date(2026, 4, 7), {"PLN"}, tmp_path, get=lambda url: {"base": "EUR"})
    assert list(tmp_path.iterdir()) == []


def test_corrupt_cache_is_refetched(tmp_path):
    _, calls = fx.load(date(2026, 4, 2), date(2026, 4, 7), {"PLN"}, tmp_path, get=lambda url: ECB)
    (cache,) = tmp_path.iterdir()
    cache.write_text("{not json")
    table, calls = fx.load(date(2026, 4, 2), date(2026, 4, 7), {"PLN"}, tmp_path, get=lambda url: ECB)
    assert calls == 1 and table.lookup("EUR", date(2026, 4, 7))[1] == date(2026, 4, 7)

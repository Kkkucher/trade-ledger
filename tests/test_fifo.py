from decimal import Decimal

from ledger.pnl import compute
from tests.helpers import trade


def test_fifo_matches_oldest_lot_first():
    (book,), anomalies = compute(
        [
            trade(1, "BUY", 10, 100),
            trade(2, "BUY", 10, 120),
            trade(3, "SELL", 15, 130),
        ]
    )
    # 10 x (130-100) + 5 x (130-120)
    assert book.realized_pnl_usd == Decimal(350)
    assert book.open_quantity == 5
    assert (book.buys, book.sells, book.quantity_sold) == (2, 1, 15)
    assert anomalies == []


def test_fees_of_all_trades_reduce_pnl_including_open_lots():
    (book,), _ = compute(
        [trade(1, "BUY", 10, 100, fee="1"), trade(2, "BUY", 5, 100, fee="2"), trade(3, "SELL", 10, 110, fee="1.5")]
    )
    assert book.fees_usd == Decimal("4.5")
    assert book.realized_pnl_usd == Decimal("95.5")


def test_sell_exceeding_holdings_is_kept_and_flagged():
    (book,), anomalies = compute([trade(1, "BUY", 30, 10), trade(2, "SELL", 50, 12), trade(3, "BUY", 20, 11)])
    assert book.realized_pnl_usd == Decimal(60)  # only the matched 30
    assert book.quantity_sold == 50
    assert book.open_quantity == 20  # bought 50, matched 30
    assert [(a.source_row, a.reason) for a in anomalies] == [(2, "sell_exceeds_holdings")]


def test_fifo_runs_across_brokers_and_uses_usd_prices():
    (book,), _ = compute(
        [trade(1, "BUY", 10, 100, broker="A"), trade(2, "SELL", 10, 100, broker="B", currency="EUR", rate="1.2")]
    )
    assert book.realized_pnl_usd == Decimal(200)


def test_tickers_are_sorted_and_independent():
    books, _ = compute([trade(1, "BUY", 1, 5, ticker="ZZ"), trade(2, "BUY", 1, 5, ticker="AA")])
    assert [b.ticker for b in books] == ["AA", "ZZ"]

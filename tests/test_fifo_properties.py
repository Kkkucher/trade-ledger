"""Property tests for FIFO P&L.

Random trade sequences are checked against a slow but obvious oracle that
expands every lot into single units, plus invariants that must hold for any input.
"""

from collections import defaultdict, deque
from decimal import Decimal

from hypothesis import given, settings
from hypothesis import strategies as st

from ledger.pnl import compute
from tests.helpers import trade

PRICES = st.decimals(min_value=Decimal("0.01"), max_value=Decimal("500"), places=2)
FEES = st.decimals(min_value=Decimal("0"), max_value=Decimal("5"), places=2)
RATES = st.sampled_from(["1", "1.1712", "0.268930", "1.342094"])

TRADE = st.fixed_dictionaries(
    {
        "side": st.sampled_from(["BUY", "SELL"]),
        "qty": st.integers(min_value=1, max_value=40),
        "price": PRICES,
        "fee": FEES,
        "ticker": st.sampled_from(["X", "Y"]),
        "broker": st.sampled_from(["A", "B", "C"]),
        "rate": RATES,
    }
)
SEQUENCES = st.lists(TRADE, min_size=1, max_size=40)

settings.register_profile("default", max_examples=300, deadline=None)
settings.load_profile("default")


def build(specs):
    return [
        trade(
            row, s["side"], s["qty"], s["price"], ticker=s["ticker"], fee=s["fee"], broker=s["broker"], rate=s["rate"]
        )
        for row, s in enumerate(specs, start=1)
    ]


def unit_oracle(trades):
    """FIFO done one share at a time: gross P&L, open quantity, oversold rows per ticker."""
    units = defaultdict(deque)
    gross = defaultdict(Decimal)
    oversold = []
    for t in trades:
        if t.side == "BUY":
            units[t.ticker].extend([t.price_usd] * int(t.quantity))
            continue
        for _ in range(int(t.quantity)):
            if not units[t.ticker]:
                oversold.append(t.source_row)
                break
            gross[t.ticker] += t.price_usd - units[t.ticker].popleft()
    return gross, {k: len(v) for k, v in units.items()}, oversold


@given(SEQUENCES)
def test_fifo_matches_unit_by_unit_oracle(specs):
    trades = build(specs)
    books, anomalies = compute(trades)
    gross, open_units, oversold = unit_oracle(trades)
    for book in books:
        assert book.gross_pnl_usd == gross[book.ticker]
        assert book.open_quantity == open_units.get(book.ticker, 0)
        assert book.realized_pnl_usd == gross[book.ticker] - book.fees_usd
    assert [a.source_row for a in anomalies] == oversold
    assert {a.reason for a in anomalies} <= {"sell_exceeds_holdings"}


@given(SEQUENCES)
def test_quantities_are_consistent(specs):
    trades = build(specs)
    books, _ = compute(trades)
    for book in books:
        assert book.open_quantity >= 0
        assert book.open_quantity == sum(lot[0] for lot in book.lots)
        assert book.matched_sold <= min(book.quantity_bought, book.quantity_sold)
        assert book.buys + book.sells == sum(1 for t in trades if t.ticker == book.ticker)
        assert book.fees_usd == sum(t.fee_usd for t in trades if t.ticker == book.ticker)


@given(SEQUENCES, st.permutations(["A", "B", "C"]))
def test_result_does_not_depend_on_which_broker_holds_a_trade(specs, relabel):
    mapping = dict(zip(["A", "B", "C"], relabel, strict=True))
    moved = [{**s, "broker": mapping[s["broker"]]} for s in specs]
    before, before_anomalies = compute(build(specs))
    after, after_anomalies = compute(build(moved))
    summary = [(b.ticker, b.realized_pnl_usd, b.open_quantity, b.quantity_sold) for b in before]
    assert summary == [(b.ticker, b.realized_pnl_usd, b.open_quantity, b.quantity_sold) for b in after]
    assert [a.source_row for a in before_anomalies] == [a.source_row for a in after_anomalies]


@given(SEQUENCES, st.data())
def test_splitting_a_trade_into_fills_keeps_pnl(specs, data):
    index = data.draw(st.integers(min_value=0, max_value=len(specs) - 1))
    target = specs[index]
    if target["qty"] < 2:
        return
    first = data.draw(st.integers(min_value=1, max_value=target["qty"] - 1))
    parts = [{**target, "qty": first}, {**target, "qty": target["qty"] - first, "fee": Decimal(0)}]
    split = specs[:index] + parts + specs[index + 1 :]
    whole, _ = compute(build(specs))
    pieces, _ = compute(build(split))
    assert [(b.ticker, b.realized_pnl_usd, b.open_quantity) for b in whole] == [
        (b.ticker, b.realized_pnl_usd, b.open_quantity) for b in pieces
    ]


@given(SEQUENCES, PRICES)
def test_flat_price_means_pnl_is_only_fees(specs, price):
    flat = [{**s, "price": price, "rate": "1"} for s in specs]
    books, _ = compute(build(flat))
    for book in books:
        assert book.gross_pnl_usd == 0
        assert book.realized_pnl_usd == -book.fees_usd

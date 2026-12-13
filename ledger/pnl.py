"""FIFO realized P&L per ticker, across brokers, in ledger order."""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field
from decimal import Decimal

from ledger.models import Anomaly, Trade


@dataclass
class TickerPnl:
    ticker: str
    buys: int = 0
    sells: int = 0
    quantity_bought: Decimal = Decimal(0)
    quantity_sold: Decimal = Decimal(0)
    matched_sold: Decimal = Decimal(0)
    gross_pnl_usd: Decimal = Decimal(0)
    fees_usd: Decimal = Decimal(0)
    lots: deque = field(default_factory=deque)  # [remaining qty, price_usd]

    @property
    def realized_pnl_usd(self) -> Decimal:
        return self.gross_pnl_usd - self.fees_usd

    @property
    def open_quantity(self) -> Decimal:
        return self.quantity_bought - self.matched_sold


def compute(ledger: list[Trade]) -> tuple[list[TickerPnl], list[Anomaly]]:
    """`ledger` must already be sorted and converted to USD."""
    books: dict[str, TickerPnl] = {}
    anomalies: list[Anomaly] = []
    for trade in ledger:
        book = books.setdefault(trade.ticker, TickerPnl(trade.ticker))
        book.fees_usd += trade.fee_usd
        if trade.side == "BUY":
            book.buys += 1
            book.quantity_bought += trade.quantity
            book.lots.append([trade.quantity, trade.price_usd])
            continue
        book.sells += 1
        book.quantity_sold += trade.quantity
        remaining = trade.quantity
        while remaining > 0 and book.lots:
            lot = book.lots[0]
            matched = min(remaining, lot[0])
            book.gross_pnl_usd += matched * (trade.price_usd - lot[1])
            book.matched_sold += matched
            remaining -= matched
            lot[0] -= matched
            if lot[0] == 0:
                book.lots.popleft()
        if remaining > 0:
            anomalies.append(trade.anomaly("sell_exceeds_holdings"))
    return [books[t] for t in sorted(books)], anomalies

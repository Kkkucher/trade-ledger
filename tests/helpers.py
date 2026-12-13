from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

from ledger.models import Trade

T0 = datetime(2026, 4, 1, 10, 0, 0, tzinfo=UTC)


def trade(row, side, qty, price, ticker="X", fee="0", broker="A", seconds=None, currency="USD", rate="1"):
    t = Trade(
        broker=broker,
        source_file="f",
        source_row=row,
        raw=f"row{row}",
        executed_at=T0 + timedelta(seconds=row if seconds is None else seconds),
        ticker=ticker,
        side=side,
        quantity=Decimal(qty),
        price=Decimal(price),
        currency=currency,
        fee=Decimal(fee),
    )
    t.fx_rate, t.fx_date = Decimal(rate), date(2026, 4, 1)
    return t

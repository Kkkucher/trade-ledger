"""Broker registry. Adding a CSV broker is one CsvBroker entry, no new code."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from ledger.models import DEFAULT_OPTIONS, Anomaly, Options, Trade
from ledger.parsers import csv_broker, json_orders


@dataclass(frozen=True)
class CsvBroker:
    code: str
    filename: str
    delimiter: str
    date_format: str
    # ledger field -> header in the file (case and spaces ignored)
    columns: dict[str, str] = field(default_factory=dict)
    decimal_comma: bool = False
    strip_suffix: bool = False  # AAPL.US -> AAPL
    currency: str | None = None  # fixed currency when the file has no currency column

    def parse(self, path: Path, options: Options = DEFAULT_OPTIONS) -> tuple[list[Trade], list[Anomaly], list[str]]:
        return csv_broker.parse(self, path, options)


@dataclass(frozen=True)
class JsonOrdersBroker:
    """Orders carry symbol, side and currency; each fill is one trade."""

    code: str
    filename: str

    def parse(self, path: Path, options: Options = DEFAULT_OPTIONS) -> tuple[list[Trade], list[Anomaly], list[str]]:
        return json_orders.parse(self, path, options)


BROKERS = (
    CsvBroker(
        code="A",
        filename="broker_a.csv",
        delimiter=",",
        date_format="%m/%d/%Y",
        columns={
            "date": "Date",
            "ticker": "Symbol",
            "side": "Side",
            "quantity": "Quantity",
            "price": "Price",
            "fee": "Commission",
        },
        currency="USD",
    ),
    CsvBroker(
        code="B",
        filename="broker_b.csv",
        delimiter=";",
        date_format="%d.%m.%Y",
        columns={
            "date": "Trade Date",
            "ticker": "Instrument",
            "side": "Direction",
            "quantity": "Quantity",
            "price": "Price",
            "currency": "Currency",
            "fee": "Fee",
        },
        decimal_comma=True,
        strip_suffix=True,
    ),
    JsonOrdersBroker(code="C", filename="broker_c.json"),
)


def by_code(code: str) -> CsvBroker | JsonOrdersBroker:
    return next(b for b in BROKERS if b.code == code)

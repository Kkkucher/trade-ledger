"""Core data types shared by parsers, pipeline and writers."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal

REASONS = (
    "duplicate",
    "bad_date",
    "missing_ticker",
    "non_positive_quantity",
    "non_positive_price",
    "unknown_currency",
    "bad_side",
    "unparseable_number",
    "sell_exceeds_holdings",
)

KNOWN_CURRENCIES = ("USD", "EUR", "PLN", "CHF", "GBP")


class RowError(Exception):
    """A row cannot enter the ledger. `reason` is one of REASONS."""

    def __init__(self, reason: str, detail: str = ""):
        assert reason in REASONS, reason
        super().__init__(f"{reason}: {detail}" if detail else reason)
        self.reason = reason


@dataclass(frozen=True)
class Options:
    """Switches for the open questions. Defaults follow the task text."""

    # "within 1 s": True keeps |dt| <= 1 s as duplicate, False only |dt| < 1 s
    dup_window_inclusive: bool = True
    # read a letter O inside a number as zero ("1O" -> 10) instead of rejecting the row
    fix_letter_o: bool = False


DEFAULT_OPTIONS = Options()


@dataclass
class Anomaly:
    source_file: str
    source_row: int
    reason: str
    raw: str


@dataclass
class Fix:
    """A recoverable format problem that was corrected; the row stays in the ledger.

    source_row 0 means the fix applies to the whole file (for example a BOM).
    """

    source_file: str
    source_row: int
    fix: str
    raw: str


@dataclass
class Trade:
    broker: str
    source_file: str
    source_row: int
    raw: str
    executed_at: datetime  # timezone aware, UTC
    ticker: str
    side: str
    quantity: Decimal
    price: Decimal
    currency: str
    fee: Decimal
    # recoverable format fixes applied while parsing, for the run summary
    fixes: list[str] = field(default_factory=list)
    # filled in by the FX step
    fx_rate: Decimal | None = None
    fx_date: date | None = None

    @property
    def trade_id(self) -> str:
        return f"{self.broker}-{self.source_row}"

    @property
    def price_usd(self) -> Decimal:
        return self.price * self.fx_rate

    @property
    def fee_usd(self) -> Decimal:
        return self.fee * self.fx_rate

    @property
    def sort_key(self) -> tuple[datetime, str]:
        return (self.executed_at, self.trade_id)

    def anomaly(self, reason: str) -> Anomaly:
        return Anomaly(self.source_file, self.source_row, reason, self.raw)

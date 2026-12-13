from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path

import pytest

from ledger import normalize as n
from ledger.brokers import by_code
from ledger.models import RowError


def reason(fn, *args, **kwargs):
    with pytest.raises(RowError) as err:
        fn(*args, **kwargs)
    return err.value.reason


@pytest.mark.parametrize("word,side", [("BUY", "BUY"), ("buy", "BUY"), (" B ", "BUY"), ("Sell", "SELL"), ("s", "SELL")])
def test_side_variants(word, side):
    assert n.parse_side(word) == side


def test_unknown_side():
    assert reason(n.parse_side, "hold") == "bad_side"


@pytest.mark.parametrize(
    "text,comma,value",
    [
        ("1 179,46", True, "1179.46"),
        ("1.179,46", True, "1179.46"),
        ("82,80", True, "82.80"),
        ("237.24", True, "237.24"),
        ("1,179.46", False, "1179.46"),
        ("1.179", True, "1179"),
        ("-1 179,46", True, "-1179.46"),
        ("1,234,567.5", False, "1234567.5"),
        (" 80 ", False, "80"),
        (100.9, False, "100.9"),
    ],
)
def test_numbers(text, comma, value):
    assert n.parse_decimal(text, decimal_comma=comma) == Decimal(value)


@pytest.mark.parametrize(
    "text", ["1O", "abc", "", "1,2,3.4.5", "0,72", "0,725", "012,345", "12,34", "1,2345.6", "1e5", "nan"]
)
def test_unparseable(text):
    assert reason(n.parse_decimal, text) == "unparseable_number"


@pytest.mark.parametrize("text", ["1 2,5", "12.34,5.6", "1.2,3,4", "0.725,5", "0 725"])
def test_unparseable_eu(text):
    assert reason(n.parse_decimal, text, decimal_comma=True) == "unparseable_number"


def test_missing_fee_is_zero():
    assert n.parse_decimal("", default=Decimal(0)) == 0


def test_ticker_suffix_case_and_spaces():
    fixes = []
    assert n.parse_ticker(" sap.de ", strip_suffix=True, fixes=fixes) == "SAP"
    assert set(fixes) == {"trimmed_spaces", "ticker_case"}
    assert reason(n.parse_ticker, "  ") == "missing_ticker"


def test_dates():
    assert n.parse_date("04/01/2026", "%m/%d/%Y") == datetime(2026, 4, 1, tzinfo=UTC)
    assert reason(n.parse_date, "13/45/2026", "%m/%d/%Y") == "bad_date"
    late = n.parse_iso_timestamp("2026-05-05T00:40:00+02:00")
    assert late == datetime(2026, 5, 4, 22, 40, tzinfo=UTC)


def write(tmp_path: Path, name: str, content: str | bytes) -> Path:
    path = tmp_path / name
    path.write_bytes(content if isinstance(content, bytes) else content.encode())
    return path


def test_broker_a_rows_bom_and_blank_lines(tmp_path):
    path = write(
        tmp_path,
        "broker_a.csv",
        b"\xef\xbb\xbfDate,Symbol,Side,Quantity,Price,Commission\n"
        b"04/01/2026,AAPL,BUY,80,231.29,1.00\n\n04/02/2026,AAPL,SELL,0,236.37,\n04/03/2026,AAPL,SELL,5,236.37,\n",
    )
    trades, anomalies, fixes = by_code("A").parse(path)
    assert [t.source_row for t in trades] == [2, 5]
    assert trades[1].fee == 0
    assert [(a.source_row, a.reason) for a in anomalies] == [(4, "non_positive_quantity")]
    assert fixes == ["bom"]


def test_broker_b_eu_format(tmp_path):
    path = write(
        tmp_path,
        "broker_b.csv",
        "Trade Date;Instrument;Direction;Quantity;Price;Currency;Fee\n"
        "01.04.2026;ASML.NL;Buy;78;1 179,46;EUR;82,80\n"
        "11.05.2026;SAP.DE;Buy;7;277,83;XYZ;2,50\n"
        "16.04.2026;ASML.NL;Buy;3;-5;EUR;2,50\n",
    )
    trades, anomalies, _ = by_code("B").parse(path)
    (t,) = trades
    assert (t.ticker, t.price, t.fee, t.currency) == ("ASML", Decimal("1179.46"), Decimal("82.80"), "EUR")
    assert [(a.source_row, a.reason) for a in anomalies] == [(3, "unknown_currency"), (4, "non_positive_price")]


def test_broker_c_fill_numbering(tmp_path):
    path = write(
        tmp_path,
        "broker_c.json",
        """{"orders": [
      {"symbol": "MSFT", "side": "b", "currency": "USD", "fills": [
        {"executed_at": "2026-04-02T11:16:04Z", "quantity": "34", "price": 411.57, "fee": 5.6},
        {"executed_at": "2026-04-02T11:16:10Z", "quantity": "1O", "price": 413.94}]},
      {"symbol": "AZN", "side": "hold", "currency": "GBP", "fills": [
        {"executed_at": "2026-04-13T12:49:02+02:00", "quantity": "10", "price": 104.98}]}]}""",
    )
    trades, anomalies, _ = by_code("C").parse(path)
    assert [(t.trade_id, t.side, t.quantity) for t in trades] == [("C-1", "BUY", Decimal(34))]
    assert [(a.source_row, a.reason) for a in anomalies] == [(2, "unparseable_number"), (3, "bad_side")]
    assert '"quantity":"1O"' in anomalies[0].raw


def test_new_csv_broker_needs_only_a_description(tmp_path):
    from ledger.brokers import CsvBroker

    spec = CsvBroker(
        code="D",
        filename="broker_d.tsv",
        delimiter="\t",
        date_format="%Y-%m-%d",
        columns={"date": "when", "ticker": "code", "side": "action", "quantity": "units", "price": "px"},
        currency="GBP",
    )
    path = write(tmp_path, "broker_d.tsv", "when\tcode\taction\tunits\tpx\n2026-04-01\tvod.l\tbuy\t100\t0.72\n")
    trades, anomalies, _ = spec.parse(path)
    assert anomalies == []
    assert (trades[0].trade_id, trades[0].ticker, trades[0].currency, trades[0].fee) == ("D-2", "VOD.L", "GBP", 0)
    assert trades[0].price == Decimal("0.72")


def test_letter_o_is_rejected_by_default_and_fixed_on_request():
    assert reason(n.parse_decimal, "1O") == "unparseable_number"
    fixes = []
    assert n.parse_decimal("1O", fix_letter_o=True, fixes=fixes) == Decimal(10)
    assert fixes == ["letter_o_as_zero"]
    assert reason(n.parse_decimal, "OO", fix_letter_o=True) == "unparseable_number"
    assert reason(n.parse_decimal, "abc", fix_letter_o=True) == "unparseable_number"


def test_leading_zero_is_a_decimal_point_in_eu_files():
    assert n.parse_decimal("0.725", decimal_comma=True) == Decimal("0.725")


@pytest.mark.parametrize("value", [float("nan"), float("inf"), Decimal("NaN"), Decimal("-Infinity")])
def test_non_finite_json_numbers_are_unparseable(value):
    assert reason(n.parse_decimal, value) == "unparseable_number"


def test_missing_or_renamed_column_stops_the_file(tmp_path):
    from ledger.parsers import InputFormatError

    path = write(tmp_path, "broker_a.csv", "Date,Symbol,Side,Quantity,Price,Fee\n04/01/2026,AAPL,BUY,1,2,0\n")
    with pytest.raises(InputFormatError, match="commission"):
        by_code("A").parse(path)


@pytest.mark.parametrize("content", ["", "\n\n"])
def test_empty_csv_is_a_clear_error(tmp_path, content):
    from ledger.parsers import InputFormatError

    with pytest.raises(InputFormatError, match="empty"):
        by_code("A").parse(write(tmp_path, "broker_a.csv", content))


@pytest.mark.parametrize("content", ["[]", '{"orders": {}}', '{"orders": [1]}', '{"orders": [{"fills": 3}]}'])
def test_wrong_json_shape_is_a_clear_error(tmp_path, content):
    from ledger.parsers import InputFormatError

    with pytest.raises(InputFormatError, match="orders"):
        by_code("C").parse(write(tmp_path, "broker_c.json", content))


def test_control_characters_do_not_shift_rows_and_column_fixes_are_logged(tmp_path):
    path = write(
        tmp_path,
        "broker_a.csv",
        "Date,Symbol,Side,Quantity,Price,Commission\r\n"
        "04/01/2026,AA\x0cPL,BUY,1,2,0\r\n"
        "04/01/2026,MSFT,BUY,1,2\r\n"
        "04/01/2026,NVDA,BUY,1,2,0,,\r\n",
    )
    trades, anomalies, _ = by_code("A").parse(path)
    assert anomalies == []
    assert [t.source_row for t in trades] == [2, 3, 4]
    assert trades[1].fixes == ["padded_missing_column"]
    assert trades[2].fixes == ["dropped_empty_column"]


def test_cli_reports_bad_input_without_traceback(tmp_path, capsys):
    from ledger.cli import main

    (tmp_path / "broker_a.csv").write_text("")
    assert main(["--input", str(tmp_path), "--out", str(tmp_path / "out")]) == 1
    assert "error:" in capsys.readouterr().err

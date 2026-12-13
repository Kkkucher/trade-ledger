"""Golden test: the committed output/ must be exactly what the code produces."""

from pathlib import Path

import pytest

from ledger import pipeline

ROOT = Path(__file__).resolve().parent.parent
RATES = next((ROOT / "rates").glob("ecb_*.json"))
FILES = ["ledger.csv", "pnl.csv", "anomalies.csv", "normalizations.csv"]


@pytest.fixture(scope="module")
def generated(tmp_path_factory):
    out = tmp_path_factory.mktemp("output")
    result = pipeline.run(ROOT / "data", out, fx_file=RATES)
    return out, result


@pytest.mark.parametrize("name", FILES)
def test_output_matches_committed(generated, name):
    out, _ = generated
    assert (out / name).read_text() == (ROOT / "output" / name).read_text(), f"regenerate output/{name}"


def test_known_data_problems_are_reported(generated):
    _, result = generated
    found = {(a.source_file, a.source_row, a.reason) for a in result.anomalies}
    assert ("broker_a.csv", 33, "bad_date") in found
    assert ("broker_b.csv", 15, "non_positive_price") in found
    assert ("broker_c.json", 19, "unparseable_number") in found
    assert ("broker_c.json", 13, "sell_exceeds_holdings") in found
    assert result.http_calls == 0


def test_every_fix_is_logged_per_row(generated):
    _, result = generated
    fixes = {(f.source_file, f.source_row, f.fix) for f in result.fixes}
    assert ("broker_a.csv", 0, "bom") in fixes
    assert ("broker_b.csv", 2, "thousands_separator") in fixes  # 1 179,46
    assert ("broker_b.csv", 12, "trimmed_spaces") in fixes  # " sap.de "
    assert ("broker_b.csv", 12, "ticker_case") in fixes


def test_open_question_switches_change_only_their_rows(tmp_path):
    from ledger.models import Options

    options = Options(dup_window_inclusive=False, fix_letter_o=True)
    result = pipeline.run(ROOT / "data", tmp_path, fx_file=RATES, options=options)
    ids = {t.trade_id for t in result.ledger}
    # AZN fill 1 s after its twin is kept; C-10 sorts before C-9 (plain string order), so C-10 wins
    assert {"C-10", "C-19"} <= ids  # and quantity "1O" is read as 10
    assert len(result.ledger) == 161
    dup_rows = {(a.source_file, a.source_row) for a in result.anomalies if a.reason == "duplicate"}
    assert ("broker_c.json", 9) in dup_rows and ("broker_c.json", 10) not in dup_rows

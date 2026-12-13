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

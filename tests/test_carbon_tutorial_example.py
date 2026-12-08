import json
import re
from html import unescape
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_tutorial_shows_verified_and_pending_market_results(capsys):
    html = (ROOT / "python_carbon_emissions_calculation_tutorial.html").read_text(
        encoding="utf-8"
    )
    example = re.search(
        r"<code>(from python_carbon_emissions_calculation_lab import calculate, as_json\n"
        r".*?)</code>",
        html,
        re.S,
    )
    assert example is not None
    exec(compile(unescape(example[1]), "carbon_tutorial_example", "exec"), {})
    output = capsys.readouterr().out
    decode = json.JSONDecoder().raw_decode
    verified, end = decode(output)
    pending, end = decode(output[end:].lstrip())
    assert verified["scope2_market"] == "46000.00"
    assert verified["total_market"] == "50660.00"
    assert pending["scope2_market"] is None
    assert pending["total_market"] is None
    assert pending["scope2_market_status"] == "pending_evidence"
    assert pending["total_location"] == verified["total_location"] == "58660.00"


def test_annual_carbon_fee_rounding_and_chiller_example():
    from decimal import Decimal as D
    from runpy import run_path

    demo = run_path(str(ROOT / "extensions" /
                        "python_carbon_emissions_calculation_tutorial" / "example.py"))
    kwh, _, _, scope1, location, _ = demo["annual_totals"]()
    fee = demo["carbon_fee"]
    total = scope1 + location
    assert total == D("28385.482")
    assert fee(total) == (D("3385.482"), D("1015644"))
    assert fee(D("25000.0015")) == (D("0.002"), D(0))
    assert fee(D("24999.999")) == (D("0.000"), D(0))
    assert fee(D("25000")) == (D("0.000"), D(0))
    assert fee(D("25000.005")) == (D("0.005"), D(1))
    avoided_kwh = D(9000000) / D("0.75") * (D("0.75") - D("0.65"))
    factor = demo["ELECTRICITY_FACTOR"] / 1000
    after = total - avoided_kwh * factor
    assert avoided_kwh == 1200000 < kwh
    assert fee(after) == (D("2826.282"), D("847884"))
    assert after - 6064982 * factor >= 25000 > after - 6064983 * factor

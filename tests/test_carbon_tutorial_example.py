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

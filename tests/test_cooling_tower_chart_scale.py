"""Protect the cooling-tower chart's shared 230 kWh scale."""
from decimal import Decimal
from pathlib import Path
import re


def test_tower_chart_shares_one_scale():
    root = Path(__file__).resolve().parents[1]
    text = (root / "python_factory_energy_metrics_tutorial.html").read_text(encoding="utf-8")
    chart = re.search(r'<figure aria-labelledby="tower-chart">(.+?)</figure>', text, re.S)
    assert chart is not None
    assert '<ul class="barlist tower-energy-bars">' in chart[1]
    rule = re.search(r'\.tower-energy-bars li\s*\{([^}]+)\}', text)
    assert rule is not None
    assert "max-content" not in rule[1]
    assert "grid-template-columns:" in rule[1]
    assert not re.search(r"<li\s[^>]*style\s*=", chart[1])
    pairs = re.findall(r'--value:([0-9.]+)%"></span></span><strong>([0-9.]+) kWh', chart[1])
    assert [Decimal(value) for _, value in pairs] == list(map(Decimal, ["230", "17", "14.715", "10"]))
    for percentage, value in pairs:
        assert abs(Decimal(percentage) - Decimal(value) / Decimal(230) * 100) < Decimal("0.005")

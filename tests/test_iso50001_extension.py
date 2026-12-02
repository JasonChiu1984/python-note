import math
import runpy
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

env = runpy.run_path(str(ROOT /
                         "extensions/python_iso50001_energy_reporting_tutorial/example.py"))


def test_prediction_band_includes_monthly_noise_and_correct_df():
    # At mean x=1: identical fitted values 2, residuals [-1, 2, -1].
    # n=3, SSE=6, df=1. Use t=1 to test geometry separately from t lookup.
    ci, pi = env["regression_intervals"]([0, 1, 2], [1, 4, 1], 1, 1)
    for actual, expected in zip(ci, (2 - math.sqrt(2), 2 + math.sqrt(2))):
        assert math.isclose(actual, expected)
    for actual, expected in zip(pi, (2 - math.sqrt(8), 2 + math.sqrt(8))):
        assert math.isclose(actual, expected)
    outside_ci, _ = env["regression_intervals"]([0, 1, 2], [1, 4, 1], 3, 1)
    assert outside_ci[1] - outside_ci[0] > ci[1] - ci[0]


def test_primary_menu_links_to_meter_reconciliation_in_reading_order():
    class MenuParser(HTMLParser):
        def __init__(self):
            super().__init__()
            self.in_menu = False
            self.links = []
            self.sections = []

        def handle_starttag(self, tag, attrs):
            attrs = dict(attrs)
            if tag == "nav" and attrs.get("aria-label") == "能源報表章節":
                self.in_menu = True
            if tag == "a" and self.in_menu:
                self.links.append(attrs.get("href"))
            if tag == "section" and "id" in attrs:
                self.sections.append("#" + attrs["id"])

        def handle_endtag(self, tag):
            if tag == "nav":
                self.in_menu = False

    menu = MenuParser()
    menu.feed((ROOT / "python_iso50001_energy_reporting_tutorial.html").read_text(encoding="utf-8"))
    expected = ["#architecture", "#calculation", "#model",
                "#meter-reconciliation", "#lab", "#review"]
    assert menu.links == expected
    assert [section for section in menu.sections if section in expected] == expected

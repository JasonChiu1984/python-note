"""Keep advertised patch releases and version filters consistent."""
from pathlib import Path
import re


PAGE = (Path(__file__).resolve().parents[1] / "PythonReleaseNote" / "index.html")


def test_report_current_releases_agree_with_cards_and_official_links():
    html = PAGE.read_text(encoding="utf-8")
    overview = html.split('id="overview"', 1)[1].split("</section>", 1)[0]
    timeline = html.split('id="timeline"', 1)[1].split("</section>", 1)[0]
    latest = re.findall(r'<strong>(3\.1[45]\.\d+)</strong>', overview)
    assert {version.rsplit(".", 1)[0] for version in latest} == {"3.14", "3.15"}
    assert len(latest) == 2
    for version in latest:
        assert f"維護版：{version}（" in html
        assert f'/downloads/release/python-{version.replace(".", "")}/' in html
    current = next(v for v in latest if v.startswith("3.15."))
    assert f">{current}</text>" in timeline
    assert ">Python 3.15 preview</a>" not in html


def test_each_release_filter_has_matching_cards():
    html = PAGE.read_text(encoding="utf-8")
    filters = re.findall(r'<button[^>]+data-filter="([^"]+)"', html)
    statuses = set(re.findall(r'<article class="version-card" data-status="([^"]+)"', html))
    assert len(filters) == len(set(filters))
    assert set(filters) == statuses | {"all"}

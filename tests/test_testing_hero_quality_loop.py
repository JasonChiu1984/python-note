from html.parser import HTMLParser
from pathlib import Path


class Diagram(HTMLParser):
    def __init__(self):
        super().__init__()
        self.figure = False
        self.field = None
        self.steps = []
        self.caption = ""

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "figure" and "quality-hero-diagram" in attrs.get("class", "").split():
            self.figure = attrs.get("aria-labelledby") == "quality-hero-caption"
        if self.figure and tag == "li":
            self.steps.append("")
            self.field = "step"
        if self.figure and tag == "figcaption" and attrs.get("id") == "quality-hero-caption":
            self.field = "caption"

    def handle_endtag(self, tag):
        if tag == "figure":
            self.figure = False
        if tag in ("li", "figcaption"):
            self.field = None

    def handle_data(self, data):
        if self.field == "step":
            self.steps[-1] += data
        if self.field == "caption":
            self.caption += data


def test_quality_loop_keeps_steps_and_return():
    root = Path(__file__).resolve().parents[1]
    diagram = Diagram()
    diagram.feed((root / "python_testing_engineering_tutorial.html").read_text(encoding="utf-8"))
    assert diagram.steps == ["單元測試", "整合測試", "品質閘門", "發布證據", "修正與回歸測試"]
    assert "修正後回到單元測試" in diagram.caption

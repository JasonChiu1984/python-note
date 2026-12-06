from html.parser import HTMLParser
from pathlib import Path


class TutorialOutline(HTMLParser):
    def __init__(self):
        super().__init__()
        self.in_toc = False
        self.menu = []
        self.sections = []

    def handle_starttag(self, tag, attributes):
        attrs = dict(attributes)
        if tag == "nav":
            self.in_toc = attrs.get("aria-label") == "章節導覽"
        if tag == "a" and self.in_toc and attrs.get("href", "").startswith("#"):
            self.menu.append(attrs["href"][1:])
        if tag == "section" and attrs.get("id"):
            self.sections.append(attrs["id"])

    def handle_endtag(self, tag):
        if tag == "nav":
            self.in_toc = False


def test_regression_tutorial_lists_existing_sections_in_order():
    page = Path(__file__).resolve().parents[1] / "python_regression_analysis_tutorial.html"
    outline = TutorialOutline()
    outline.feed(page.read_text(encoding="utf-8"))
    assert outline.sections[-1] == "extension"
    assert len(outline.sections) == len(set(outline.sections))
    assert outline.menu == outline.sections


def test_fastapi_tutorial_menu_tracks_reading_order():
    page = Path(__file__).resolve().parents[1] / "python_fastapi_engineering_tutorial.html"
    outline = TutorialOutline()
    outline.feed(page.read_text(encoding="utf-8"))
    assert len(outline.menu) == len(set(outline.menu)) == 12
    assert all(outline.sections.count(anchor) == 1 for anchor in outline.menu)
    assert outline.menu == [section for section in outline.sections if section in outline.menu]

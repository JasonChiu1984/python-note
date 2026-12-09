"""Keep the batch scheduler's chapter links in the actual reading order."""
from html.parser import HTMLParser
from pathlib import Path


class TutorialStructure(HTMLParser):
    def __init__(self):
        super().__init__()
        self.in_chapter_nav = False
        self.links = []
        self.sections = []

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "nav":
            self.in_chapter_nav = attrs.get("aria-label") == "章節導覽"
        elif tag == "a" and self.in_chapter_nav:
            href = attrs.get("href", "")
            if href.startswith("#"):
                self.links.append(href[1:])
        elif tag == "section" and "id" in attrs:
            self.sections.append(attrs["id"])

    def handle_endtag(self, tag):
        if tag == "nav":
            self.in_chapter_nav = False


def test_batch_scheduler_chapter_links_follow_reading_order():
    page = Path(__file__).resolve().parents[1] / "python_batch_scheduler_engineering_tutorial.html"
    structure = TutorialStructure()
    structure.feed(page.read_text(encoding="utf-8"))
    chapters = {
        "handover-runbook", "overview", "architecture", "setup",
        "configuration", "example", "verification", "troubleshooting", "best-practices",
    }
    assert set(structure.links) == chapters
    assert structure.links == [section for section in structure.sections if section in chapters]
    assert len(structure.links) == len(chapters)

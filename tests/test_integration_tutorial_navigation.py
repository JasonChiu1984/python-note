"""Contract checks for the integration tutorial's authored section menu."""
from html.parser import HTMLParser
from pathlib import Path
import unittest


class TutorialOutline(HTMLParser):
    def __init__(self):
        super().__init__()
        self.in_menu = False
        self.in_main = False
        self.links = []
        self.sections = []

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "nav":
            self.in_menu = attrs.get("aria-label") == "章節導覽"
        if tag == "main":
            self.in_main = True
        if tag == "a" and self.in_menu and attrs.get("href", "").startswith("#"):
            self.links.append(attrs["href"][1:])
        if tag == "section" and self.in_main and "id" in attrs:
            self.sections.append(attrs["id"])

    def handle_endtag(self, tag):
        if tag == "nav":
            self.in_menu = False
        if tag == "main":
            self.in_main = False


class IntegrationTutorialNavigationTests(unittest.TestCase):
    def test_authored_links_follow_the_main_section_order(self):
        path = Path(__file__).resolve().parents[1] / "python_integration_resilience_tutorial.html"
        outline = TutorialOutline()
        outline.feed(path.read_text(encoding="utf-8"))
        # The hero and generated extension are not part of this authored menu.
        self.assertEqual(outline.links, [
            section for section in outline.sections if section not in {"top", "extension"}
        ])
        self.assertEqual(len(outline.links), len(set(outline.links)))
        self.assertIn("contract-research", outline.links)

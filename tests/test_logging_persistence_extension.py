import runpy
from pathlib import Path

import pytest

demo = runpy.run_path(str(Path(__file__).resolve().parents[1] /
                          "extensions/python_logging_persistence_research_tutorial/example.py"))


def test_explicit_rollback_keeps_cursor_and_readings_consistent_after_reopen(tmp_path):
    path = tmp_path / "state.db"
    conn = demo["open_db"](path)
    try:
        with pytest.raises(RuntimeError, match="4–6"):
            demo["process"](conn, crash_after=5)
    finally:
        conn.close()

    conn = demo["open_db"](path)
    try:
        assert conn.execute("SELECT last_seq FROM checkpoint").fetchone() == (3,)
        assert conn.execute("SELECT seq FROM reading ORDER BY seq").fetchall() == [(1,), (2,), (3,)]
        assert demo["process"](conn) == 3
        assert conn.execute("SELECT last_seq FROM checkpoint").fetchone() == (10,)
        assert conn.execute("SELECT seq FROM reading ORDER BY seq").fetchall() == [(i,) for i in range(1, 11)]
        assert demo["process"](conn) == 10
        assert conn.execute("SELECT count(*) FROM reading").fetchone() == (10,)
    finally:
        conn.close()


def test_chapter_menu_includes_transaction_recovery_in_reading_order():
    from html.parser import HTMLParser

    class Outline(HTMLParser):
        def __init__(self):
            super().__init__()
            self.inside_menu = False
            self.links = []
            self.sections = []

        def handle_starttag(self, tag, attributes):
            attrs = dict(attributes)
            if tag == "nav":
                self.inside_menu = True
            if tag == "a" and self.inside_menu and attrs.get("href", "").startswith("#"):
                self.links.append(attrs["href"][1:])
            if tag == "section" and attrs.get("id"):
                self.sections.append(attrs["id"])

        def handle_endtag(self, tag):
            if tag == "nav":
                self.inside_menu = False

    page = Path(__file__).resolve().parents[1] / "python_logging_persistence_research_tutorial.html"
    outline = Outline()
    outline.feed(page.read_text(encoding="utf-8"))
    assert outline.sections[-1] == "extension"
    assert len(outline.sections) == len(set(outline.sections))
    assert outline.links == outline.sections

import runpy
from html.parser import HTMLParser
from pathlib import Path
from xml.etree import ElementTree

import pytest

EXAMPLE = Path(__file__).resolve().parents[1] / "extensions/python_excel_data_processing_tutorial/example.py"


def test_false_formula_cache_is_typed_boolean_and_preserved():
    example = runpy.run_path(str(EXAMPLE))
    root = ElementTree.fromstring(example["SHEET"])
    cell = root.find(".//m:c[@r='D2']", example["NS"])
    assert cell.get("t") == "b"
    assert cell.find("m:v", example["NS"]).text == "0"
    assert ("D2", "公式", "=C2>24，快取值 0") in list(example["read_cells"](example["make_xlsx"]()))


@pytest.mark.parametrize("value_element", ["", "<v/>", "<v></v>"])
def test_formula_without_saved_result(value_element):
    example = runpy.run_path(str(EXAMPLE))
    build = example["make_xlsx"]
    build.__globals__["SHEET"] = example["SHEET"].replace("<f>C3&gt;24</f>", "<f>C3&gt;24</f>" + value_element)
    assert ("D3", "公式", "=C3>24，無已儲存的公式結果") in list(example["read_cells"](build()))


def test_inline_address_preserves_leading_zeros():
    example = runpy.run_path(str(EXAMPLE))
    assert ("B2", "字串", "001") in list(example["read_cells"](example["make_xlsx"]()))


def test_excel_contents_cover_sections_in_reading_order():
    class Outline(HTMLParser):
        def __init__(self):
            super().__init__()
            self.in_contents = False
            self.menu = []
            self.sections = []

        def handle_starttag(self, tag, attrs):
            attrs = dict(attrs)
            if tag == "nav":
                self.in_contents = attrs.get("aria-label") == "章節導覽"
            if tag == "a" and self.in_contents and attrs.get("href", "").startswith("#"):
                self.menu.append(attrs["href"][1:])
            if tag == "section" and attrs.get("id"):
                self.sections.append(attrs["id"])

        def handle_endtag(self, tag):
            if tag == "nav":
                self.in_contents = False

    outline = Outline()
    page = EXAMPLE.parents[2] / "python_excel_data_processing_tutorial.html"
    outline.feed(page.read_text(encoding="utf-8"))
    assert "extension" in outline.sections
    assert len(outline.sections) == len(set(outline.sections))
    assert outline.menu == outline.sections


def test_xlsx_architecture_does_not_draw_content_types_as_relationship_source():
    source = EXAMPLE.with_name("diagram-xlsx-package-architecture.svg").read_text(encoding="utf-8")
    root = ElementTree.fromstring(source)
    ns = {"svg": "http://www.w3.org/2000/svg"}
    arrows = [line for group in root.findall("svg:g", ns)
              if "marker-end" in group.attrib
              for line in group.findall("svg:line", ns)]
    assert not any(line.get("x1") == "165" and line.get("y1") == "98" for line in arrows)
    assert any(line.get("x1") == "165" and line.get("y1") == "182"
               and line.get("y2") == "210" for line in arrows)
    page = EXAMPLE.parents[2] / "python_excel_data_processing_tutorial.html"
    assert source.strip() in page.read_text(encoding="utf-8")


@pytest.mark.parametrize(("coordinate", "damaged", "force_type", "message"), [
    ("A1", "錯誤欄位", None, None),
    ("E3", "=C2>24", None, "E3"),
    ("E3", "=C3>24", "s", "E3"),
    ("E4", True, None, "E4"),
])
def test_excel_report_does_not_announce_success_before_validation(
    tmp_path, monkeypatch, capsys, coordinate, damaged, force_type, message,
):
    import sys
    from unittest.mock import patch

    workbook = pytest.importorskip("openpyxl").Workbook
    script = EXAMPLE.parents[2] / "python_excel_data_processing_lab.py"
    output = tmp_path / "report.xlsx"
    original_save = workbook.save

    def save_with_damaged_cell(book, filename):
        cell = book["HVAC點表"][coordinate]
        cell.value = damaged
        if force_type is not None:
            cell.data_type = force_type
        return original_save(book, filename)

    monkeypatch.setattr(sys, "argv", [str(script), str(output)])
    with patch.object(workbook, "save", save_with_damaged_cell):
        with pytest.raises(AssertionError, match=message):
            runpy.run_path(str(script), run_name="__main__")
    assert list(tmp_path.iterdir()) == []
    assert "讀回驗證通過" not in capsys.readouterr().out

    runpy.run_path(str(script), run_name="__main__")
    assert list(tmp_path.iterdir()) == [output]
    assert "讀回驗證通過" in capsys.readouterr().out


def test_excel_report_rejects_optimized_mode_before_writing(tmp_path):
    import subprocess
    import sys

    pytest.importorskip("openpyxl")
    script = EXAMPLE.parents[2] / "python_excel_data_processing_lab.py"
    output = tmp_path / "report.xlsx"
    result = subprocess.run(
        [sys.executable, "-O", str(script), str(output)],
        capture_output=True, text=True, timeout=20, check=False,
    )
    assert result.returncode == 2
    assert "python -O" in result.stderr
    assert "讀回驗證通過" not in result.stdout
    assert not output.exists()


@pytest.mark.parametrize("raced", [False, True])
def test_excel_report_never_replaces_existing_destination(tmp_path, monkeypatch, capsys, raced):
    import sys

    pytest.importorskip("openpyxl")
    script = EXAMPLE.parents[2] / "python_excel_data_processing_lab.py"
    output = tmp_path / "report.xlsx"
    marker = b"destination owned by another writer"
    monkeypatch.setattr(sys, "argv", [str(script), str(output)])

    if raced:
        link = Path.hardlink_to

        def publish_with_competitor(path, target):
            assert path == output
            assert target.parent == output.parent and target.is_file()
            output.write_bytes(marker)
            link(path, target)

        monkeypatch.setattr(Path, "hardlink_to", publish_with_competitor)
    else:
        output.write_bytes(marker)

    with pytest.raises(FileExistsError):
        runpy.run_path(str(script), run_name="__main__")
    assert output.read_bytes() == marker
    assert list(tmp_path.iterdir()) == [output]
    assert "讀回驗證通過" not in capsys.readouterr().out

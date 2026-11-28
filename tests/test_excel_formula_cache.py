import runpy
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

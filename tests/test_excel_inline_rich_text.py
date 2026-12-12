"""Regression checks for the isolated stdlib worksheet XML teaching example."""
import importlib.util
import io
from pathlib import Path
import unittest
from zipfile import ZipFile


source = (Path(__file__).resolve().parents[1] / "extensions"
          / "python_excel_data_processing_tutorial" / "example.py")
spec = importlib.util.spec_from_file_location("excel_xml_example", source)
assert spec is not None and spec.loader is not None
lab = importlib.util.module_from_spec(spec)
spec.loader.exec_module(lab)


def read(sheet):
    buf = io.BytesIO()
    with ZipFile(buf, "w") as z:
        z.writestr("xl/worksheets/sheet1.xml", sheet)
    return {ref: (kind, val) for ref, kind, val in lab.read_cells(buf.getvalue())}


class ExcelInlineRichText(unittest.TestCase):
    def test_two_rich_point_ids_stay_distinct(self):
        sheet = lab.SHEET.replace("<t>001</t>", "<r><t>00</t></r><r><t>1</t></r>")
        sheet = sheet.replace("<t>002</t>", "<r><t>00</t></r><r><t>2</t></r>")
        fit = read(sheet)
        self.assertEqual((fit["B2"], fit["B3"]), (("字串", "001"), ("字串", "002")))

    def test_excludes_phonetic_text_and_keeps_whitespace_and_empty_runs(self):
        sheet = lab.SHEET.replace(
            "<t>001</t>",
            '<r><t>管</t></r><r><t>線</t></r><rPh sb="0" eb="2"><t>かんせん</t></rPh>',
        )
        sheet = sheet.replace(
            "<t>002</t>", '<r><t xml:space="preserve"> A </t></r><r><t/></r><r><t>B</t></r>'
        )
        result = read(sheet)
        self.assertEqual(result["B2"], ("字串", "管線"))
        self.assertEqual(result["B3"], ("字串", " A B"))

    def test_plain_ids_and_other_zero_values_keep_their_meaning(self):
        sheet = lab.SHEET.replace("</row>\n</sheetData>",
                                  '<c r="E3" t="s"><v>0</v></c></row>\n</sheetData>')
        result = read(sheet)
        self.assertEqual(result["B2"], ("字串", "001"))
        self.assertEqual(result["D2"], ("公式", "=C2>24，快取值 0"))
        self.assertEqual(result["D3"], ("公式", "=C3>24，無已儲存的公式結果"))
        self.assertEqual(result["E3"], ("共用字串索引", 0))

    def test_missing_inline_container_reports_cell_reference(self):
        broken = lab.SHEET.replace("<is><t>001</t></is>", "")
        with self.assertRaisesRegex(ValueError, r"B2: inlineStr"):
            read(broken)

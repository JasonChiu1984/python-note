"""Regression for row errors versus schema errors in the point-list lesson."""
import csv
import io
import runpy
import subprocess
import sys
import unittest
import tempfile
from pathlib import Path

EXAMPLE = Path(__file__).resolve().parents[1] / "extensions/python_intermediate_engineering_tutorial/example.py"
demo = runpy.run_path(str(EXAMPLE))
collect_points = demo["collect_points"]
SchemaError = demo["SchemaError"]
HEADER = "name,addr,scale,unit\n"


class PointTableTest(unittest.TestCase):
    def test_invalid_rows_do_not_reserve_names_or_abort_later_rows(self):
        cases = [
            ("BROKEN,17", "欄位缺少"),
            ("BROKEN,17,1.0", "欄位缺少"),
            ("BROKEN,17,1.0, ", "欄位缺少"),
            ("BROKEN,17,1.0,degC,unexpected", "欄位缺少"),
            ("BROKEN,17,nan,degC", "有限數值"),
            ("BROKEN,17,inf,degC", "有限數值"),
            ("BROKEN,17,-inf,degC", "有限數值"),
            ("BROKEN,17,1e999,degC", "有限數值"),
            ("BROKEN,17,bad,degC", "格式錯誤"),
            ("BROKEN,65536,1,degC", "位址超出範圍"),
        ]
        for invalid, message in cases:
            with self.subTest(invalid=invalid):
                with self.assertLogs("points", level="WARNING") as logs:
                    points = collect_points(HEADER + invalid + "\nBROKEN,17,0.1,degC\n")
                self.assertEqual([(p.name, p.addr, p.scale, p.unit) for p in points],
                                 [("BROKEN", 17, 0.1, "degC")])
                self.assertEqual(len(logs.output), 1)
                self.assertIn(message, logs.output[0])

    def test_blank_name_is_rejected_and_finite_scales_are_preserved(self):
        with self.assertLogs("points", level="WARNING") as logs:
            points = collect_points(HEADER + ",0,1,degC\nA,0,0,degC\nB,65535,-1,degC\n")
        self.assertIn("欄位缺少", logs.output[0])
        self.assertEqual([(p.addr, p.scale) for p in points], [(0, 0.0), (65535, -1.0)])

    def test_schema_errors_are_not_point_errors(self):
        for text in ("", "name,adress,scale,unit\nA,1,1,degC\n",
                     "name,addr,addr,scale,unit\nA,1,2,1,degC\n",
                     "name,addr,scale,unit,\nA,1,1,degC,\n"):
            with self.subTest(text=text):
                with self.assertRaises(SchemaError):
                    collect_points(text)
        self.assertFalse(issubclass(SchemaError, demo["PointError"]))

    def test_reordered_and_metadata_columns_are_supported(self):
        points = collect_points("unit,addr,scale,name,comment\nC,1,0.1,A,optional\n")
        self.assertEqual([(p.name, p.addr, p.scale, p.unit) for p in points], [("A", 1, 0.1, "C")])
        self.assertEqual(collect_points(HEADER), [])

    def test_duplicate_valid_name_is_rejected(self):
        with self.assertLogs("points", level="WARNING") as logs:
            points = collect_points(HEADER + "A,1,0.1,C\nA,2,0.2,C\n")
        self.assertEqual([(p.name, p.addr) for p in points], [("A", 1)])
        self.assertIn("名稱重複", logs.output[0])

    def test_unclosed_quote_aborts_whole_file_without_success(self):
        header = "name,addr,scale,unit,note\n"
        for text in (
            header + 'FIRST,0,1,degC,ok\nBROKEN,1,1,degC,"未關引號\nSENTINEL,2,1,degC,ok\n',
            '"name,addr,scale,unit\nFIRST,0,1,degC\n',
            header + 'FIRST,0,1,degC,ok\nBROKEN,1,1,degC,"note"x\nSENTINEL,2,1,degC,ok\n',
        ):
            with self.subTest(text=text):
                with self.assertLogs("points", level="INFO") as logs:
                    with self.assertRaises(csv.Error):
                        collect_points(text)
                self.assertEqual(len(logs.output), 1)
                self.assertIn("中止", logs.output[0])
                self.assertNotIn("完成", logs.output[0])

    def test_valid_multiline_metadata_retains_following_record(self):
        stream = io.StringIO(newline="")
        csv.writer(stream).writerows([
            ["name", "addr", "scale", "unit", "note"],
            ["FIRST", 0, 1, "degC", "ok"],
            ["MULTILINE", 1, 1, "degC", '合法\r\n第二行,"備註"'],
            ["BAD", 2, "abc", "degC", "skip"],
            ["SENTINEL", 3, 1, "degC", "ok"],
        ])
        with self.assertLogs("points", level="WARNING") as logs:
            points = collect_points(stream.getvalue())
        self.assertEqual([p.name for p in points], ["FIRST", "MULTILINE", "SENTINEL"])
        self.assertIn("第 4 列格式錯誤", logs.output[0])

    def test_documented_utf8_file_boundary(self):
        text = HEADER + "AHU_溫度,0,1,degC\r\n"
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "point.csv"
            for encoding in ("utf-8", "utf-8-sig"):
                with self.subTest(encoding=encoding):
                    path.write_bytes(text.encode(encoding))
                    with path.open(encoding="utf-8-sig", newline="") as f:
                        rows = list(csv.DictReader(f, strict=True))
                    self.assertEqual(rows[0]["name"], "AHU_溫度")
            path.write_bytes(b"\xff")
            with self.assertRaises(UnicodeDecodeError):
                with path.open(encoding="utf-8-sig", newline="") as f:
                    list(csv.DictReader(f, strict=True))

    def test_original_script_output_remains_unchanged(self):
        proc = subprocess.run([sys.executable, str(EXAMPLE)], check=True, capture_output=True, text=True)
        self.assertEqual(proc.stdout.splitlines(), [
            "WARNING 第 4 列格式錯誤：could not convert string to float: 'abc'",
            "WARNING 第 6 列位址超出範圍：70000",
            "INFO 點位表驗證 完成（耗時已記錄，不印出以保持輸出可重現）",
            "有效點位 3 個： {'degC': ['AHU1_SAT', 'AHU1_RAT'], 'kW': ['CH1_KW']}",
        ])
        self.assertEqual(proc.stderr, "")


if __name__ == "__main__":
    unittest.main()

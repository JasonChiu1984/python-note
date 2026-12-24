"""Regression: reject invalid numeric evidence instead of reporting invalid OEE."""
import runpy
import subprocess
import sys
import unittest
from pathlib import Path

EXAMPLE = Path(__file__).resolve().parents[1] / "extensions/python_equipment_utilization_tutorial/example.py"
demo = runpy.run_path(str(EXAMPLE))
oee = demo["full_window_oee"]


class EquipmentOeeTest(unittest.TestCase):
    def test_nonfinite_inputs_rejected(self):
        for invalid in (float("nan"), float("inf"), -float("inf")):
            for args in ((invalid, 690, 30), (28800, invalid, 30), (28800, 690, invalid)):
                with self.subTest(args=args):
                    with self.assertRaises(ValueError):
                        oee(*args, counts_cover_window=True)

    def test_nonfinite_result_rejected(self):
        with self.assertRaises(ValueError):
            oee(1.0, 1e308, 10.0, counts_cover_window=True)

    def test_valid_zero_and_missing_window_remain_distinct(self):
        self.assertEqual(oee(28800, 0, 30, counts_cover_window=True), 0.0)
        self.assertIsNone(oee(28800, 690, 30, counts_cover_window=False))
        self.assertEqual(oee(28800, 690, 30, counts_cover_window=True), 0.71875)
        for args in ((0, 690, 30), (28800, -1, 30), (28800, 690, 0)):
            with self.subTest(args=args):
                with self.assertRaises(ValueError):
                    oee(*args, counts_cover_window=True)

    def test_original_example_output(self):
        output = subprocess.run([sys.executable, str(EXAMPLE)], capture_output=True,
                                text=True, check=True)
        self.assertIn("狀態涵蓋率 95.8%", output.stdout)
        self.assertIn("全窗可用率範圍：80.2%～84.4%", output.stdout)
        self.assertIn("全窗 OEE = 690 × 30s ÷ 28800s = 71.9%", output.stdout)
        self.assertEqual(output.stderr, "")


if __name__ == "__main__":
    unittest.main()

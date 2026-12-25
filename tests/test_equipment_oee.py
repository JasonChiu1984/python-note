"""Regression: OEE evidence and transition-log time accounting."""
from datetime import datetime, timedelta, timezone
import runpy
import subprocess
import sys
import unittest
from pathlib import Path

EXAMPLE = Path(__file__).resolve().parents[1] / "extensions/python_equipment_utilization_tutorial/example.py"
demo = runpy.run_path(str(EXAMPLE))
oee = demo["full_window_oee"]
durations = demo["durations"]
planned = demo["PLANNED"]
events = demo["EVENTS"]
minute = timedelta(minutes=1)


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


class EquipmentWindowTest(unittest.TestCase):
    def check_minutes(self, log, expected, **kwargs):
        acc = durations(planned, log, **kwargs)
        self.assertEqual({k: v / minute for k, v in acc.items()}, expected)
        self.assertTrue(all(v > timedelta() for v in acc.values()))
        self.assertEqual(sum(acc.values(), timedelta()), planned[1] - planned[0])
        return acc

    def test_original_state_accounting(self):
        self.check_minutes(events, {"run": 385, "stop_changeover": 30,
                                    "unknown": 20, "stop_fault": 45})

    def test_late_first_event_accounts_for_opening_gap(self):
        acc = self.check_minutes([("08:20", "run"), *events[1:]],
                                 {"run": 365, "stop_changeover": 30,
                                  "unknown": 40, "stop_fault": 45})
        span = planned[1] - planned[0]
        unknown, run = acc["unknown"], acc["run"]
        self.assertEqual(f"{(span - unknown) / span:.1%}", "91.7%")
        self.assertEqual(f"{run / span:.1%}～{(run + unknown) / span:.1%}",
                         "76.0%～84.4%")
        self.assertEqual(oee(span.total_seconds(), 690, 30, counts_cover_window=True),
                         0.71875)

    def test_empty_and_right_edge_only(self):
        for log in ([], [("16:00", "run")], [("16:01", "run")]):
            with self.subTest(log=log):
                self.check_minutes(log, {"unknown": 480})

    def test_prior_requires_verification_and_clips_to_window(self):
        early = [("07:40", "run"), *events[1:]]
        self.check_minutes(early, {"run": 285, "stop_changeover": 30,
                                   "unknown": 120, "stop_fault": 45})
        self.check_minutes(early, {"run": 385, "stop_changeover": 30,
                                   "unknown": 20, "stop_fault": 45}, prior_valid=True)
        self.check_minutes([("07:10", "run"), ("07:50", "unknown")],
                           {"unknown": 480}, prior_valid=True)
        self.check_minutes([("07:40", "run")], {"run": 480}, prior_valid=True)

    def test_exact_bounds_no_zero_or_negative_segments(self):
        expected = {"run": 385, "stop_changeover": 30, "unknown": 20,
                    "stop_fault": 45}
        self.check_minutes([*events, ("16:00", "stop_fault"), ("16:20", "run")],
                           expected)
        self.check_minutes([("08:00", "run"), ("16:00", "unknown")], {"run": 480})

    def test_reject_bad_order_duplicates_and_invalid_window(self):
        for log in ([("08:00", "run"), ("10:10", "stop_changeover"), ("09:40", "run")],
                    [("08:00", "run"), ("08:00", "run")],
                    [("08:00", "run"), ("08:00", "unknown")],
                    [("16:20", "run"), ("16:10", "unknown")]):
            with self.subTest(log=log):
                with self.assertRaises(ValueError):
                    durations(planned, log)
        for invalid in ((planned[0], planned[0]), planned[::-1],
                        (planned[0], datetime(2026, 11, 21, 8)),
                        (planned[0], planned[1].replace(tzinfo=timezone.utc))):
            with self.subTest(planned=invalid):
                with self.assertRaises(ValueError):
                    durations(invalid, [])


if __name__ == "__main__":
    unittest.main()

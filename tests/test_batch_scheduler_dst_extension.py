import io
import runpy
import unittest
from contextlib import redirect_stdout
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

EXAMPLE = (
    Path(__file__).resolve().parents[1]
    / "extensions/python_batch_scheduler_engineering_tutorial/example.py"
)


class BatchSchedulerDSTExtensionTests(unittest.TestCase):
    def setUp(self):
        try:
            self.ny = ZoneInfo("America/New_York")
            ZoneInfo("Asia/Taipei")
        except ZoneInfoNotFoundError:
            self.skipTest("需要 IANA 時區資料")

    def test_fixed_window_errors_match_utc_day_boundaries(self):
        day_window = runpy.run_path(str(EXAMPLE))["day_window"]
        cases = [
            (date(2026, 3, 8), "2026-03-08T05:00:00+00:00",
             "2026-03-09T04:00:00+00:00", 23, 1),
            (date(2026, 11, 1), "2026-11-01T04:00:00+00:00",
             "2026-11-02T05:00:00+00:00", 25, -1),
        ]
        for day, start, end, hours, deviation in cases:
            with self.subTest(day=day):
                a, b, h = day_window(day, self.ny)
                self.assertEqual(a.astimezone(timezone.utc), datetime.fromisoformat(start))
                self.assertEqual(b.astimezone(timezone.utc), datetime.fromisoformat(end))
                self.assertEqual(h, hours)
                self.assertEqual(
                    a.astimezone(timezone.utc) + timedelta(hours=24) - b.astimezone(timezone.utc),
                    timedelta(hours=deviation),
                )

    def test_example_prints_direction_and_local_cutoff_for_both_transitions(self):
        output = io.StringIO()
        with redirect_stdout(output):
            runpy.run_path(str(EXAMPLE), run_name="__main__")
        actual = output.getvalue()
        self.assertIn("03-09 01:00 EDT，相對日界 +1 小時", actual)
        self.assertIn("11-01 23:00 EST，相對日界 -1 小時", actual)
        self.assertEqual(actual.count("固定 24 小時結束於"), 2)
        self.assertEqual(actual.count("已完成，略過（冪等）"), 1)

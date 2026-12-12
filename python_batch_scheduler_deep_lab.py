"""離線排程實驗：Python 3.11+；只在記憶體 SQLite 寫入合成彙總。"""
from argparse import ArgumentParser
from contextlib import closing
from datetime import date, datetime, time, timedelta, timezone
import json
import sqlite3
import unittest
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError


class DemoRetryable(RuntimeError):
    """教學注入的可重試例外。"""


def _utc_day_boundary(day, tz):
    wall = datetime.combine(day, time.min)
    candidates = sorted({wall.replace(tzinfo=tz, fold=fold).astimezone(timezone.utc)
                         for fold in (0, 1)})
    if len(candidates) == 1:
        return candidates[0]
    earlier, later = candidates
    if earlier.astimezone(tz).replace(tzinfo=None) == wall:
        # A backward shift across midnight can split a local date into two UTC ranges.
        raise ValueError(f"{day} 在 {tz.key} 的午夜重複，單一 UTC 區間需另訂政策")
    # Allow a forward gap only when the later candidate is the actual calendar boundary.
    before = (later - timedelta(microseconds=1)).astimezone(tz).date()
    after = later.astimezone(tz).date()
    if not before < day <= after:
        raise ValueError(f"{day} 在 {tz.key} 的午夜不存在，無法直接確定行政日界線")
    return later


def daily_bounds(logical_date, zone):
    """只為可由本例確認的行政日建立單一 UTC [start,end)。"""
    d = date.fromisoformat(logical_date)
    tz = ZoneInfo(zone)
    start, end = (_utc_day_boundary(day, tz) for day in (d, d + timedelta(days=1)))
    if end <= start:
        raise ValueError(f"{logical_date} 在 {zone} 未形成正長度的行政日區間")
    return start, end


def prepare(db):
    db.executescript("""
    CREATE TABLE run_ledger(run_key TEXT PRIMARY KEY, attempts INTEGER NOT NULL,
        status TEXT NOT NULL CHECK(status IN ('retryable','done')));
    CREATE TABLE daily_summary(run_key TEXT PRIMARY KEY, units INTEGER NOT NULL);
    """)


def rollback_if_open(db):
    if db.in_transaction:
        db.rollback()


def run(db, logical_date, zone="UTC", fail_for_demo=False):
    start, end = daily_bounds(logical_date, zone)
    # This lab has one report stream. A time-zone spelling is not a job ID.
    key = f"daily-summary:v2:{start.isoformat()}:{end.isoformat()}"
    result_context = {"run_key": key, "requested_zone": zone}
    try:
        # 只示範短的本機 transaction，不在持鎖期間等外部網路。
        db.execute("BEGIN IMMEDIATE")
        old = db.execute("SELECT status FROM run_ledger WHERE run_key=?",
                         (key,)).fetchone()
        if old and old[0] == "done":
            db.commit()
            return {"result": "duplicate_skipped", **result_context}
        db.execute("INSERT INTO run_ledger VALUES (?,1,'retryable') "
                   "ON CONFLICT(run_key) DO UPDATE SET attempts=attempts+1", (key,))
        db.commit()
        db.execute("BEGIN IMMEDIATE")
        # 若兩個 caller 交錯，前者已提交時後者不再寫。
        status = db.execute("SELECT status FROM run_ledger WHERE run_key=?",
                            (key,)).fetchone()[0]
        if status == "done":
            db.commit()
            return {"result": "duplicate_skipped", **result_context}
        db.execute("INSERT INTO daily_summary VALUES (?,?)", (key, 42))
        if fail_for_demo:
            raise DemoRetryable("合成錯誤：結果與完成狀態都不能提交")
        db.execute("UPDATE run_ledger SET status='done' WHERE run_key=?", (key,))
        db.commit()
    except DemoRetryable:
        rollback_if_open(db)
        return {"result": "retryable", **result_context}
    except BaseException:
        rollback_if_open(db)
        raise
    return {"result": "committed", **result_context,
            "utc_duration_hours": (end - start).total_seconds() / 3600}


class Tests(unittest.TestCase):
    def test_restart_and_replay(self):
        with closing(sqlite3.connect(":memory:", isolation_level=None)) as db:
            prepare(db)
            self.assertEqual(run(db, "2025-03-09", fail_for_demo=True)["result"], "retryable")
            self.assertEqual(db.execute("SELECT COUNT(*) FROM daily_summary").fetchone()[0], 0)
            self.assertEqual(run(db, "2025-03-09")["result"], "committed")
            self.assertEqual(run(db, "2025-03-09")["result"], "duplicate_skipped")
            self.assertEqual(db.execute("SELECT COUNT(*) FROM daily_summary").fetchone()[0], 1)
            self.assertEqual(db.execute("SELECT attempts,status FROM run_ledger").fetchone(),
                             (2, "done"))

    def test_aliases_share_retry_and_commit(self):
        day = "2026-12-12"
        try:
            self.assertEqual(daily_bounds(day, "UTC"), daily_bounds(day, "Etc/UTC"))
        except ZoneInfoNotFoundError:
            self.skipTest("沒有 UTC／Etc/UTC 時區資料")
        with closing(sqlite3.connect(":memory:", isolation_level=None)) as db:
            prepare(db)
            first = run(db, day, "UTC", fail_for_demo=True)
            self.assertEqual(db.execute("SELECT COUNT(*) FROM daily_summary").fetchone()[0], 0)
            second = run(db, day, "Etc/UTC")
            replay = run(db, day, "UTC")
            self.assertEqual([r["result"] for r in (first, second, replay)],
                             ["retryable", "committed", "duplicate_skipped"])
            self.assertEqual({r["run_key"] for r in (first, second, replay)}, {first["run_key"]})
            self.assertEqual(second["requested_zone"], "Etc/UTC")
            self.assertEqual(db.execute("SELECT COUNT(*) FROM daily_summary").fetchone()[0], 1)
            self.assertEqual(db.execute("SELECT attempts,status FROM run_ledger").fetchall(),
                             [(2, "done")])

    def test_same_date_different_utc_bounds_are_distinct(self):
        day = "2026-12-12"
        try:
            self.assertNotEqual(daily_bounds(day, "UTC"), daily_bounds(day, "Asia/Taipei"))
        except ZoneInfoNotFoundError:
            self.skipTest("沒有 UTC／Asia/Taipei 時區資料")
        with closing(sqlite3.connect(":memory:", isolation_level=None)) as db:
            prepare(db)
            a, b = (run(db, day, zone) for zone in ("UTC", "Asia/Taipei"))
            self.assertEqual([a["result"], b["result"]], ["committed", "committed"])
            self.assertNotEqual(a["run_key"], b["run_key"])
            self.assertEqual(db.execute("SELECT COUNT(*) FROM daily_summary").fetchone()[0], 2)

    def test_separate_intervals(self):
        with closing(sqlite3.connect(":memory:", isolation_level=None)) as db:
            prepare(db)
            for day in ("2025-03-09","2025-03-10"):
                self.assertEqual(run(db, day)["result"], "committed")
            self.assertEqual(db.execute("SELECT COUNT(*) FROM daily_summary").fetchone()[0], 2)

    def test_skipped_civil_day_does_not_write(self):
        try:
            before = daily_bounds("2011-12-29", "Pacific/Apia")
            after = daily_bounds("2011-12-31", "Pacific/Apia")
            taipei = daily_bounds("2025-03-09", "Asia/Taipei")
        except ZoneInfoNotFoundError:
            self.skipTest("沒有 IANA 時區資料；請依部署政策提供時區資料")
        self.assertEqual(before[1], after[0])
        for start, end in (before, after, taipei):
            self.assertEqual(end - start, timedelta(hours=24))
        with closing(sqlite3.connect(":memory:", isolation_level=None)) as db:
            prepare(db)
            with self.assertRaisesRegex(ValueError, "未形成正長度"):
                run(db, "2011-12-30", "Pacific/Apia")
            self.assertFalse(db.in_transaction)
            for table in ("run_ledger", "daily_summary"):
                self.assertEqual(db.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0], 0)

    def test_repeated_midnight_rejected_before_ledger_write(self):
        zone = "America/Goose_Bay"
        try:
            tz = ZoneInfo(zone)
        except ZoneInfoNotFoundError:
            self.skipTest("沒有 IANA 時區資料")
        gap = datetime(2009, 11, 1, 3, 1, tzinfo=timezone.utc)
        self.assertEqual(gap.astimezone(tz).date(), date(2009, 10, 31))
        self.assertEqual((gap - timedelta(minutes=1)).astimezone(tz).date(),
                         date(2009, 11, 1))
        with closing(sqlite3.connect(":memory:", isolation_level=None)) as db:
            prepare(db)
            for day in ("2009-10-31", "2009-11-01"):
                with self.subTest(day=day), self.assertRaisesRegex(ValueError, "午夜重複"):
                    run(db, day, zone)
            self.assertFalse(db.in_transaction)
            for table in ("run_ledger", "daily_summary"):
                self.assertEqual(db.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0], 0)

    def test_midnight_gap_at_exact_boundary(self):
        try:
            start, end = daily_bounds("2018-11-04", "America/Sao_Paulo")
        except ZoneInfoNotFoundError:
            self.skipTest("沒有 IANA 時區資料")
        self.assertEqual(start, datetime(2018, 11, 4, 3, tzinfo=timezone.utc))
        self.assertEqual(end - start, timedelta(hours=23))

    def test_dst(self):
        try:
            pairs = [daily_bounds(day, "America/New_York")
                     for day in ("2025-03-09", "2025-11-02")]
        except ZoneInfoNotFoundError:
            self.skipTest("沒有 IANA time zone資料；請依部署政策提供時區資料")
        self.assertEqual([(end-start).total_seconds()/3600 for start,end in pairs], [23,25])


def main():
    p = ArgumentParser(description=__doc__)
    p.add_argument("--test", action="store_true")
    p.add_argument("--date", default="2025-03-09", help="邏輯日 YYYY-MM-DD")
    p.add_argument("--zone", default="UTC", help="IANA 時區名稱")
    args = p.parse_args()
    if args.test:
        tests = unittest.defaultTestLoader.loadTestsFromTestCase(Tests)
        return 0 if unittest.TextTestRunner().run(tests).wasSuccessful() else 1
    try:
        with closing(sqlite3.connect(":memory:", isolation_level=None)) as db:
            prepare(db)
            stages = [run(db, args.date, args.zone, fail_for_demo=i == 0) for i in range(3)]
            print(json.dumps({"stages": stages, "stored_rows": db.execute(
                "SELECT COUNT(*) FROM daily_summary").fetchone()[0]}, ensure_ascii=False, indent=2))
    except (ValueError, ZoneInfoNotFoundError) as error:
        p.error(str(error))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

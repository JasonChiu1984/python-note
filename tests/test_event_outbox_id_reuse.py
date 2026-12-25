"""Committed event IDs must survive outbox retention cleanup."""
import contextlib
import io
from pathlib import Path
import runpy
import unittest


EXAMPLE = runpy.run_path(str(Path(__file__).resolve().parents[1] /
    "extensions/python_event_driven_reliability_tutorial/example.py"))


class OutboxIdentityTests(unittest.TestCase):
    def test_purge_all_sent_then_new_event(self):
        self.check_purge("DELETE FROM outbox WHERE sent=1", [1, 2])

    def test_purge_current_maximum_then_new_event(self):
        self.check_purge("DELETE FROM outbox WHERE sent=1 AND id=(SELECT max(id) FROM outbox)", [2])

    def test_purge_lower_id_then_new_event(self):
        self.check_purge("DELETE FROM outbox WHERE sent=1 AND id=(SELECT min(id) FROM outbox)", [1])

    def check_purge(self, cleanup, removed):
        db = EXAMPLE["setup"]()
        self.addCleanup(db.close)
        deliver = EXAMPLE["make_consumer"](db)
        with contextlib.redirect_stdout(io.StringIO()):
            EXAMPLE["change_setpoint"](db, "CH-01", 7.0)
            EXAMPLE["change_setpoint"](db, "CH-01", 7.5)
            EXAMPLE["dispatch"](db, deliver)
            db.execute(cleanup)
            remaining = [row[0] for row in db.execute("SELECT id FROM outbox ORDER BY id")]
            self.assertEqual(remaining, [i for i in (1, 2) if i not in removed])
            EXAMPLE["change_setpoint"](db, "CH-01", 8.5)
            # Delivered successfully but not marked; retry must not duplicate audit.
            with self.assertRaises(RuntimeError):
                EXAMPLE["dispatch"](db, deliver, crash_before_mark=True)
            self.assertEqual(db.execute("SELECT id FROM outbox WHERE sent=0").fetchall(), [(3,)])
            EXAMPLE["dispatch"](db, deliver)
        self.assertEqual(db.execute("SELECT value FROM setpoint").fetchall(), [(8.5,)])
        self.assertEqual(db.execute("SELECT event_id, value FROM audit ORDER BY event_id").fetchall(),
                         [(1, 7.0), (2, 7.5), (3, 8.5)])
        self.assertEqual(db.execute("SELECT count(*) FROM outbox WHERE sent=0").fetchone(), (0,))

    def test_repeated_purge_and_replay(self):
        db = EXAMPLE["setup"]()
        self.addCleanup(db.close)
        deliver = EXAMPLE["make_consumer"](db)
        with contextlib.redirect_stdout(io.StringIO()):
            for i in range(1, 51):
                EXAMPLE["change_setpoint"](db, "CH-01", i)
                with self.assertRaises(RuntimeError):
                    EXAMPLE["dispatch"](db, deliver, crash_before_mark=True)
                EXAMPLE["dispatch"](db, deliver)
                db.execute("DELETE FROM outbox WHERE sent=1")
        self.assertEqual(db.execute("SELECT event_id,value FROM audit ORDER BY event_id").fetchall(),
                         [(i, float(i)) for i in range(1, 51)])
        self.assertEqual(db.execute("SELECT count(*) FROM outbox").fetchone(), (0,))


if __name__ == "__main__":
    unittest.main()

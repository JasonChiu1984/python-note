from __future__ import annotations

from pathlib import Path
import sqlite3
import tempfile
import unittest

from database_unit_of_work.service import NoteService
from database_unit_of_work.uow import UnitOfWork


class DatabaseUnitOfWorkTest(unittest.TestCase):
    def setUp(self) -> None:
        self._tmpdir = tempfile.TemporaryDirectory()
        self.database_path = Path(self._tmpdir.name) / "notes.db"
        self.service = NoteService(self.database_path)

    def tearDown(self) -> None:
        self._tmpdir.cleanup()

    def _hold_write_lock(self) -> sqlite3.Connection:
        writer = sqlite3.connect(self.database_path, isolation_level=None)
        writer.execute("BEGIN IMMEDIATE")
        writer.execute("INSERT INTO notes(title) VALUES ('uncommitted by other writer')")
        self.addCleanup(writer.close)
        return writer

    def test_create_and_list_open_notes(self) -> None:
        self.service.create_note("first")
        self.service.create_note("second")

        notes = self.service.list_open_notes()

        self.assertEqual([note.title for note in notes], ["first", "second"])
        self.assertEqual({note.status for note in notes}, {"open"})

    def test_unique_title_constraint_is_enforced(self) -> None:
        self.service.create_note("same")

        with self.assertRaises(sqlite3.IntegrityError):
            self.service.create_note("same")

    def test_rollback_discards_uncommitted_note(self) -> None:
        with self.assertRaises(RuntimeError):
            self.service.create_then_fail("should rollback")

        self.assertEqual(self.service.list_open_notes(), [])

    def test_blank_title_rejected_before_transaction(self) -> None:
        with self.assertRaises(ValueError):
            self.service.create_note("   ")
        self.assertEqual(self.service.list_open_notes(), [])

    def test_read_does_not_wait_for_another_writer(self) -> None:
        self.service.create_note("pump inspection")
        fast = NoteService(self.database_path, timeout=0.1)
        self._hold_write_lock()

        # Read-only UoW must not queue for the write lock; it also must not
        # see the other connection's uncommitted row.
        titles = [note.title for note in fast.list_open_notes()]
        self.assertEqual(titles, ["pump inspection"])

    def test_write_times_out_while_another_writer_holds_lock(self) -> None:
        fast = NoteService(self.database_path, timeout=0.1)
        writer = self._hold_write_lock()

        with self.assertRaises(sqlite3.OperationalError):
            fast.create_note("blocked")
        writer.rollback()
        self.assertEqual(self.service.list_open_notes(), [])

    def test_complete_note_marks_done_once(self) -> None:
        note = self.service.create_note("replace AHU filter")

        self.service.complete_note(note.id)

        self.assertEqual(self.service.list_open_notes(), [])
        with self.assertRaises(LookupError):
            self.service.complete_note(note.id)  # already done

    def test_complete_unknown_note_raises(self) -> None:
        with self.assertRaises(LookupError):
            self.service.complete_note(999)

    def test_schema_version_recorded_once(self) -> None:
        NoteService(self.database_path)
        self.service.create_note("a")
        self.service.list_open_notes()
        with UnitOfWork.open(self.database_path, write=False) as uow:
            count = uow._conn.execute("SELECT COUNT(*) FROM schema_migrations").fetchone()[0]
        self.assertEqual(count, 1)

    def test_read_only_uow_cannot_commit(self) -> None:
        with self.assertRaises(RuntimeError):
            with UnitOfWork.open(self.database_path, write=False) as uow:
                uow.commit()


if __name__ == "__main__":
    unittest.main()

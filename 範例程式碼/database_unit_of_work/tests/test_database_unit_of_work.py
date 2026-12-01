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

    def test_wal_journal_mode_is_enabled(self) -> None:
        conn = sqlite3.connect(str(self.database_path))
        try:
            mode = conn.execute("PRAGMA journal_mode").fetchone()[0]
        finally:
            conn.close()
        self.assertEqual(mode.lower(), "wal")

    def test_read_only_unit_of_work_rejects_commit(self) -> None:
        with UnitOfWork.open(self.database_path, read_only=True) as uow:
            with self.assertRaises(RuntimeError):
                uow.commit()


    def test_timeout_is_not_overwritten(self) -> None:
        with UnitOfWork.open(self.database_path, timeout=0.050) as uow:
            self.assertIsNotNone(uow._conn)
            assert uow._conn is not None
            self.assertEqual(uow._conn.execute("PRAGMA busy_timeout").fetchone()[0], 50)

    def test_read_only_connection_rejects_writes_before_rollback(self) -> None:
        self.service.create_note("existing")
        with UnitOfWork.open(self.database_path, read_only=True) as uow:
            with self.assertRaises(sqlite3.OperationalError) as cm:
                uow.notes.add("must not be inserted")
            self.assertEqual(cm.exception.sqlite_errorcode, sqlite3.SQLITE_READONLY)
            self.assertEqual([note.title for note in uow.notes.list_by_status()], ["existing"])

    def test_read_only_open_does_not_create_missing_database(self) -> None:
        missing = self.database_path.with_name("missing.db")
        with self.assertRaises(sqlite3.OperationalError):
            with UnitOfWork.open(missing, read_only=True):
                self.fail("missing read-only database opened")
        self.assertFalse(missing.exists())

    def test_read_only_uri_keeps_literal_path_characters(self) -> None:
        path = self.database_path.with_name("備註 #1% notes.db")
        service = NoteService(path)
        service.create_note("existing")
        self.assertEqual([note.title for note in service.list_open_notes()], ["existing"])


    def test_commit_ends_transaction_and_invalidates_retained_handle(self) -> None:
        with self.assertRaisesRegex(ValueError, "after commit"):
            with UnitOfWork.open(self.database_path) as uow:
                repo = uow.notes
                repo.add("kept")
                uow.commit()
                with self.assertRaises(RuntimeError):
                    _ = uow.notes
                with self.assertRaises(sqlite3.ProgrammingError):
                    repo.add("must not escape")
                raise ValueError("after commit")

        self.assertEqual([note.title for note in self.service.list_open_notes()], ["kept"])

    def test_rollback_ends_transaction_and_invalidates_retained_handle(self) -> None:
        with UnitOfWork.open(self.database_path) as uow:
            repo = uow.notes
            repo.add("discarded")
            uow.rollback()
            with self.assertRaises(RuntimeError):
                _ = uow.notes
            with self.assertRaises(sqlite3.ProgrammingError):
                repo.add("must not escape")

        self.assertEqual(self.service.list_open_notes(), [])

    def test_active_unit_of_work_cannot_be_reentered(self) -> None:
        with UnitOfWork.open(self.database_path) as uow:
            with self.assertRaisesRegex(RuntimeError, "active transaction"):
                with uow:
                    self.fail("nested entry must not replace outer transaction")
            uow.notes.add("kept")
            uow.commit()

        self.assertEqual([note.title for note in self.service.list_open_notes()], ["kept"])


if __name__ == "__main__":
    unittest.main()

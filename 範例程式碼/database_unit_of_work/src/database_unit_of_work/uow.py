from __future__ import annotations

from pathlib import Path
import sqlite3
from types import TracebackType

from .repository import NoteRepository


class UnitOfWork:
    """One connection, one transaction; uncommitted work is always rolled back.

    The UoW never runs migrations: schema setup happens once in
    ``initialize_database`` so a read-only request never needs the write lock.
    """

    def __init__(self, conn: sqlite3.Connection, *, write: bool = True) -> None:
        self._conn = conn
        self._write = write
        self.notes = NoteRepository(conn)
        self._committed = False

    @classmethod
    def open(
        cls,
        database_path: str | Path,
        *,
        write: bool = True,
        timeout: float = 5.0,
    ) -> "UnitOfWork":
        # isolation_level=None: the UoW issues BEGIN/COMMIT itself instead of
        # relying on sqlite3's implicit BEGIN before DML.
        conn = sqlite3.connect(str(database_path), timeout=timeout, isolation_level=None)
        try:
            conn.row_factory = sqlite3.Row
            conn.execute("PRAGMA foreign_keys = ON")  # per connection, before BEGIN
        except BaseException:
            conn.close()
            raise
        return cls(conn, write=write)

    def __enter__(self) -> "UnitOfWork":
        try:
            # Writers take the write lock up front (waits up to timeout);
            # readers use a deferred BEGIN and never queue behind a writer.
            self._conn.execute("BEGIN IMMEDIATE" if self._write else "BEGIN")
        except BaseException:
            self._conn.close()
            raise
        return self

    def commit(self) -> None:
        if not self._write:
            raise RuntimeError("read-only unit of work cannot commit")
        self._conn.commit()
        self._committed = True

    def rollback(self) -> None:
        self._conn.rollback()

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        try:
            if exc_type is not None or not self._committed:
                self.rollback()
        finally:
            self._conn.close()  # released even if rollback itself fails

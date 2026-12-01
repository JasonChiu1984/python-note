from __future__ import annotations

from pathlib import Path
import sqlite3
from types import TracebackType

from .repository import NoteRepository
from .schema import initialize_database


class UnitOfWork:
    def __init__(
        self,
        database_path: str | Path,
        *,
        read_only: bool = False,
        timeout: float = 5.0,
    ) -> None:
        self._database_path = Path(database_path)
        self._read_only = read_only
        self._timeout = timeout
        self._conn: sqlite3.Connection | None = None
        self._notes: NoteRepository | None = None

    @property
    def notes(self) -> NoteRepository:
        if self._notes is None:
            raise RuntimeError("UnitOfWork has no active transaction; open a new with block")
        return self._notes

    @classmethod
    def initialize(cls, database_path: str | Path, *, timeout: float = 5.0) -> None:
        conn = sqlite3.connect(str(database_path), timeout=timeout)
        try:
            conn.row_factory = sqlite3.Row
            conn.execute("PRAGMA journal_mode = WAL")
            initialize_database(conn)
        finally:
            conn.close()

    @classmethod
    def open(
        cls,
        database_path: str | Path,
        *,
        read_only: bool = False,
        timeout: float = 5.0,
    ) -> "UnitOfWork":
        return cls(database_path, read_only=read_only, timeout=timeout)

    def __enter__(self) -> "UnitOfWork":
        if self._conn is not None:
            raise RuntimeError("UnitOfWork already has an active transaction")
        if self._read_only:
            target = self._database_path.resolve().as_uri() + "?mode=ro"
        else:
            target = str(self._database_path)

        conn = sqlite3.connect(
            target,
            isolation_level=None,
            timeout=self._timeout,
            uri=self._read_only,
        )
        try:
            conn.row_factory = sqlite3.Row
            conn.execute("PRAGMA foreign_keys = ON")
            conn.execute("BEGIN" if self._read_only else "BEGIN IMMEDIATE")
        except BaseException:
            conn.close()
            raise

        self._conn = conn
        self._notes = NoteRepository(conn)
        return self

    def commit(self) -> None:
        if self._conn is None:
            raise RuntimeError("UnitOfWork is not active")
        if self._read_only:
            raise RuntimeError("cannot commit a read-only UnitOfWork")
        self._conn.commit()
        self._close()

    def rollback(self) -> None:
        conn = self._conn
        if conn is None:
            return
        try:
            if conn.in_transaction:
                conn.rollback()
        finally:
            self._close()

    def _close(self) -> None:
        conn = self._conn
        self._conn = None
        self._notes = None
        if conn is not None:
            conn.close()

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        self.rollback()

from __future__ import annotations

from contextlib import closing
from pathlib import Path
import sqlite3

SCHEMA_VERSION = "20260513_001"


def initialize_database(database_path: str | Path, *, timeout: float = 5.0) -> None:
    """Apply the schema once, in its own short transaction (not per request)."""
    with closing(sqlite3.connect(str(database_path), timeout=timeout)) as conn:
        with conn:  # commit on success, rollback on error; closing() closes
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS schema_migrations (
                    version TEXT PRIMARY KEY,
                    applied_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS notes (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    title TEXT NOT NULL UNIQUE,
                    status TEXT NOT NULL DEFAULT 'open',
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    CHECK (length(trim(title)) > 0),
                    CHECK (status IN ('open', 'done', 'archived'))
                )
                """
            )
            conn.execute("CREATE INDEX IF NOT EXISTS idx_notes_status ON notes(status)")
            conn.execute(
                "INSERT OR IGNORE INTO schema_migrations(version) VALUES (?)",
                (SCHEMA_VERSION,),
            )

from __future__ import annotations

from pathlib import Path

from .repository import Note
from .schema import initialize_database
from .uow import UnitOfWork


class NoteService:
    def __init__(self, database_path: str | Path, *, timeout: float = 5.0) -> None:
        self._database_path = database_path
        self._timeout = timeout
        initialize_database(database_path, timeout=timeout)  # once, not per request

    def _uow(self, *, write: bool) -> UnitOfWork:
        return UnitOfWork.open(self._database_path, write=write, timeout=self._timeout)

    def create_note(self, title: str) -> Note:
        normalized_title = title.strip()
        if not normalized_title:
            raise ValueError("title must not be blank")

        with self._uow(write=True) as uow:
            note = uow.notes.add(normalized_title)
            uow.commit()
        return note  # reported only after COMMIT succeeded and the UoW closed

    def complete_note(self, note_id: int) -> None:
        with self._uow(write=True) as uow:
            if not uow.notes.mark_done(note_id):
                raise LookupError(f"no open note with id {note_id}")
            uow.commit()

    def create_then_fail(self, title: str) -> None:
        with self._uow(write=True) as uow:
            uow.notes.add(title.strip())
            raise RuntimeError("simulated failure before commit")

    def list_open_notes(self) -> list[Note]:
        # Read-only: deferred BEGIN, no commit; __exit__ ends the read transaction.
        with self._uow(write=False) as uow:
            return uow.notes.list_by_status("open")

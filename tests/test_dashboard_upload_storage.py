# Copyright (c) 2026 Zhambyl Yermagambet
"""Keep no upload file that has no row: the prune finds the files only through their rows."""

from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import TYPE_CHECKING, cast

import pytest
from fastapi import HTTPException

from api.application import file_upload_storage as storage

if TYPE_CHECKING:
    from app.provider_audit_storage import Recorder
    from app.services.uploads import UploadService
    from domain.uploads import StoredUpload

CONTENT = b"notes"


class RecordingUploads:
    """Keep each row, or refuse it as a write lock that is held longer than the busy timeout."""

    def __init__(self, *, locked: bool) -> None:
        """Start with no rows."""
        self.locked = locked
        self.rows: list[StoredUpload] = []

    def record(self, stored_upload: StoredUpload) -> None:
        """Keep the row, or refuse it.

        Raises:
            sqlite3.OperationalError: If the database is locked.

        """
        if self.locked:
            message = "database is locked"
            raise sqlite3.OperationalError(message)
        self.rows.append(stored_upload)


class NoAudit:
    """Accept each audit record."""

    def error(self, *_arguments: object) -> None:
        """Accept an error."""

    def state_file(self, *_arguments: object) -> None:
        """Accept a state file."""


def test_a_refused_row_removes_its_file(tmp_path: Path) -> None:
    """The upload fails, and its file does not stay on disk with no row."""
    written = _written(tmp_path)

    with pytest.raises(sqlite3.OperationalError):
        storage.record_upload(cast("UploadService", RecordingUploads(locked=True)), written)

    assert not Path(written.stored_path).exists()


def test_a_failed_write_leaves_no_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """A write that stops after some bytes leaves no part of the file."""
    monkeypatch.setattr(Path, "write_bytes", _short_write)

    with pytest.raises(HTTPException):
        _written(tmp_path)

    files = [path for path in tmp_path.rglob("*") if path.is_file()]
    assert not files


def test_a_recorded_upload_keeps_its_file(tmp_path: Path) -> None:
    """A recorded row and its whole file stay together."""
    written = _written(tmp_path)
    uploads = RecordingUploads(locked=False)

    storage.record_upload(cast("UploadService", uploads), written)

    assert uploads.rows == [written]
    assert Path(written.stored_path).read_bytes() == CONTENT


def _written(tmp_path: Path) -> StoredUpload:
    path = str(tmp_path / "uploads" / "session-one" / "token-notes.txt")
    storage.write_upload(path, CONTENT, "session-one", "notes.txt", cast("Recorder", NoAudit()))
    return storage.stored_upload(path, "session-one", "notes.txt", "text/plain", len(CONTENT))


def _short_write(path: Path, file_bytes: bytes) -> int:
    with path.open("wb") as stream:
        stream.write(file_bytes[:1])
    message = "No space left on device"
    raise OSError(message)

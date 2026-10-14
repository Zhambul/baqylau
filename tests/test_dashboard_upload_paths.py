# Copyright (c) 2026 Zhambyl Yermagambet
"""Check that each upload directory is in the uploads directory."""

from __future__ import annotations

from pathlib import Path

import pytest

from dashboard import paths
from domain.ids import SessionId


@pytest.mark.parametrize("session_id", ["..", ".", "...", "session-one", "../session-one"])
def test_upload_directory_stays_in_uploads(
    session_id: str,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Keep the upload directory of each session name in the uploads directory.

    The session name pattern of an upload accepts "..", and the file went to
    the data directory.
    """
    monkeypatch.setenv("BAQYLAU_DATA_DIR", str(tmp_path))
    uploads = Path(paths.uploads_directory()).resolve()

    directory = Path(paths.session_uploads_directory(SessionId(session_id))).resolve()

    assert directory.parent == uploads

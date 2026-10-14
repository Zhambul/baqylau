# Copyright (c) 2026 Zhambyl Yermagambet
"""Load and follow one terminal pane session model."""

from typing import Protocol

import _daemon
import _http
import _model
from pydantic import ValidationError

STREAM_STALL_SECONDS = 35.0
# A command whose start is older than this many pages shows no output.
MAXIMUM_OLDER_PAGES = 20


class PaneReader(Protocol):
    """Provide pane operations required by stream transport."""

    model: _model.SessionModel

    def apply(self, event: str, event_payload: str) -> None:
        """Apply one stream event."""
        ...

    def deferred_repaint(self) -> None:
        """Apply a deferred repaint."""
        ...


def _snapshot(path: str, host: str, port: int) -> _model.SnapshotDocument | None:
    payload = _daemon.get(path, host, port)
    if payload is None:
        return None
    try:
        return _model.SnapshotDocument.model_validate_json(payload)
    except ValidationError:
        return None


def _page(path: str, host: str, port: int) -> _model.EntryPageDocument | None:
    payload = _daemon.get(path, host, port)
    if payload is None:
        return None
    try:
        return _model.EntryPageDocument.model_validate_json(payload)
    except ValidationError:
        return None


def connect(pane: PaneReader, host: str, port: int, session_id: str) -> bool:
    """Load a snapshot and its matching entry pages into a new model.

    The stream sends each entry after the entry cursor of the pages. Without
    the pages, that cursor is zero, and the stream sends the full session again.
    The pane keeps its old model until the new model is complete, so a pane
    that cannot connect does not paint an empty session.

    Returns:
        True if a valid snapshot and its entry pages were loaded.

    """
    snapshot = _snapshot(_http.SESSION_DATA_PATH % session_id, host, port)
    if snapshot is None:
        return False
    model = _model.SessionModel()
    model.apply_snapshot(snapshot)
    pages = _pages(session_id, model.cursor, host, port)
    if pages is None:
        return False
    for page in pages:
        model.apply_page(page)
    pane.model = model
    return True


def _pages(session_id: str, cursor: int, host: str, port: int) -> list[_model.EntryPageDocument] | None:
    """Read the newest entry page, then older pages until each shell part has its start.

    The model drops a shell part whose start it does not have. A long command
    can fill the newest page with its output, and its start is then in an
    older page.

    Returns:
        The pages, oldest first, or None for a failed read.

    """
    page = _page(_http.SESSION_ENTRIES_PATH % (session_id, cursor), host, port)
    if page is None:
        return None
    pages = [page]
    while (
        pages[0].has_more
        and len(pages) <= MAXIMUM_OLDER_PAGES
        and _model.lacks_shell_start(entry for read in pages for entry in read.entries)
    ):
        path = _http.SESSION_OLDER_ENTRIES_PATH % (session_id, cursor, pages[0].oldest_cursor)
        older = _page(path, host, port)
        if older is None:
            return None
        pages.insert(0, older)
    return pages


def follow(pane: PaneReader, host: str, port: int, session_id: str) -> None:
    """Apply stream events until the connection ends."""
    event_name = ""
    model = pane.model
    stream_path = _http.SESSION_STREAM_PATH % (session_id, model.cursor, model.entry_cursor)
    for line in _daemon.lines(
        f"{stream_path}&include_application=false",
        host,
        port,
        STREAM_STALL_SECONDS,
    ):
        if line.startswith("event: "):
            event_name = line[len("event: ") :]
        elif line.startswith("data: "):
            if event_name == "error":
                return
            pane.apply(event_name, line[len("data: ") :])
        else:
            pane.deferred_repaint()

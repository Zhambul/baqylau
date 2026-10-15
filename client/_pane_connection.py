# Copyright (c) 2026 Zhambyl Yermagambet
"""Load and follow one terminal pane session model."""

from typing import Protocol

import _daemon
import _http
import _model
from pydantic import BaseModel, ValidationError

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

    def shows_whole_feed(self, model: _model.SessionModel) -> bool:
        """Tell whether a paint of the model shows each item of its feed."""
        ...


def _read[DocumentT: BaseModel](
    path: str, host: str, port: int, shape: type[DocumentT],
) -> DocumentT | None:
    payload = _daemon.get(path, host, port)
    if payload is None:
        return None
    try:
        return shape.model_validate_json(payload)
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
    snapshot = _read(_http.SESSION_DATA_PATH % session_id, host, port, _model.SnapshotDocument)
    if snapshot is None:
        return False
    pages: list[_model.EntryPageDocument] = []
    model = _model_of(snapshot, pages)
    while not pages or _reads_older(pane, model, pages):
        page = _read(_entries_path(session_id, snapshot.cursor, pages), host, port, _model.EntryPageDocument)
        if page is None:
            return False
        pages.insert(0, page)
        model = _model_of(snapshot, pages)
    pane.model = model
    return True


def _entries_path(session_id: str, cursor: int, pages: list[_model.EntryPageDocument]) -> str:
    """Name the newest entry page, or the page before the oldest page that the pane has.

    Returns:
        The path of the next entry page.

    """
    if not pages:
        return _http.SESSION_ENTRIES_PATH % (session_id, cursor)
    return _http.SESSION_OLDER_ENTRIES_PATH % (session_id, cursor, pages[0].oldest_cursor)


def _reads_older(pane: PaneReader, model: _model.SessionModel, pages: list[_model.EntryPageDocument]) -> bool:
    """Tell whether the pane reads the entry page before its oldest page.

    The model drops a shell part whose start it does not have. A long command
    can fill the newest page with its output, and its start is then in an
    older page. Each item of an older page is older than each item of the
    model. Thus an older page cannot change a paint that does not show the
    oldest item of the model, and the pane does not read it.

    Returns:
        True if a shell part has no start, and the pane shows each item of its model.

    """
    return (
        pages[0].has_more
        and len(pages) <= MAXIMUM_OLDER_PAGES
        and _model.lacks_shell_start(entry for read in pages for entry in read.entries)
        and pane.shows_whole_feed(model)
    )


def _model_of(snapshot: _model.SnapshotDocument, pages: list[_model.EntryPageDocument]) -> _model.SessionModel:
    """Build a model from a snapshot and its entry pages, oldest page first.

    Returns:
        The new model.

    """
    model = _model.SessionModel()
    model.apply_snapshot(snapshot)
    for page in pages:
        model.apply_page(page)
    return model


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

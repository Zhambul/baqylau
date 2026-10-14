# Copyright (c) 2026 Zhambyl Yermagambet
"""A pane that cannot read its entry page does not stream the whole session again.

The stream sends each entry after `after_entry`. A pane without its page had
the entry cursor zero, so the daemon sent each entry of the session again, at
the time when the daemon was already slow.
"""

from __future__ import annotations

import json
from typing import TYPE_CHECKING

from tests import test_client_loading

if TYPE_CHECKING:
    import pytest

SESSION_ID = "session-one"
CURSOR = 4
SNAPSHOT = json.dumps({
    "cursor": CURSOR,
    "session": {
        "session_id": SESSION_ID, "harness": "claude_code", "title": None, "state": "running",
        "working_directory": "/test-data", "started_at": 1.0, "finished_at": None, "account": None,
        "lead_actor_id": "lead", "goal": None, "tasks": [],
    },
    "actors": [],
    "live": True,
    "repository": None,
}).encode()
PAGE = json.dumps({"items": [], "oldest_cursor": CURSOR, "has_more": False}).encode()


class _Daemon:
    """Reply to a read with a fixed document, or with nothing."""

    def __init__(self, replies: dict[str, bytes | None]) -> None:
        self._replies = replies

    def get(self, path: str, _host: str, _port: int) -> bytes | None:
        """Read one fixed reply.

        Returns:
            The reply of the path, or None for a failed read.

        """
        return self._replies.get(path)


class _Pane:
    """Keep the model, and ignore the stream events."""

    def __init__(self) -> None:
        self.model = test_client_loading.load_shared("_model").SessionModel()

    def apply(self, event: str, event_payload: str) -> None:
        """Ignore one stream event."""

    def deferred_repaint(self) -> None:
        """Ignore a deferred repaint."""


def _connected(monkeypatch: pytest.MonkeyPatch, page: bytes | None) -> bool:
    connection = test_client_loading.load_shared("_pane_connection")
    http = test_client_loading.load_http()
    replies = {
        http.SESSION_DATA_PATH % SESSION_ID: SNAPSHOT,
        http.SESSION_ENTRIES_PATH % (SESSION_ID, CURSOR): page,
    }
    monkeypatch.setattr(connection._daemon, "get", _Daemon(replies).get)  # noqa: SLF001 -- Replace the daemon read.
    return bool(connection.connect(_Pane(), "127.0.0.1", 1, SESSION_ID))


def test_pane_without_its_page_connects_again(monkeypatch: pytest.MonkeyPatch) -> None:
    """A failed page read does not start the stream, so the pane connects again later."""
    assert not _connected(monkeypatch, None)


def test_pane_with_its_entry_page_connects(monkeypatch: pytest.MonkeyPatch) -> None:
    """A pane with its snapshot and its page follows the stream."""
    assert _connected(monkeypatch, PAGE)

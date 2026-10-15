# Copyright (c) 2026 Zhambyl Yermagambet
"""A pane that cannot read its entry page does not stream the whole session again.

The stream sends each entry after `after_entry`. A pane without its page had
the entry cursor zero, so the daemon sent each entry of the session again, at
the time when the daemon was already slow. A command that fills the newest
page with its output has its start in an older page, and the pane reads it.
"""

from __future__ import annotations

import json
from typing import TYPE_CHECKING

from tests import client_test_models, test_client_loading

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
SHELL_ID = "build"
NEWEST_ROW = 3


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
    """Keep the model, ignore the stream events, and show each feed item."""

    def __init__(self) -> None:
        self.model = test_client_loading.load_shared("_model").SessionModel()

    def apply(self, event: str, event_payload: str) -> None:
        """Ignore one stream event."""

    def deferred_repaint(self) -> None:
        """Ignore a deferred repaint."""

    def shows_whole_feed(self, _model: object) -> bool:
        """Show each feed item of each model.

        Returns:
            True.

        """
        return True


def _connected(
    monkeypatch: pytest.MonkeyPatch,
    page: bytes | None,
    older: dict[str, bytes] | None = None,
) -> _Pane | None:
    connection = test_client_loading.load_shared("_pane_connection")
    http = test_client_loading.load_http()
    replies = {
        http.SESSION_DATA_PATH % SESSION_ID: SNAPSHOT,
        http.SESSION_ENTRIES_PATH % (SESSION_ID, CURSOR): page,
        **(older or {}),
    }
    monkeypatch.setattr(connection._daemon, "get", _Daemon(replies).get)  # noqa: SLF001 -- Replace the daemon read.
    pane = _Pane()
    return pane if connection.connect(pane, "127.0.0.1", 1, SESSION_ID) else None


def _shell_page(rows: list[tuple[int, str]], *, has_more: bool) -> bytes:
    entries = []
    for row, kind in rows:
        body: dict[str, client_test_models.JsonValue] = {"shell_id": SHELL_ID}
        if kind == "shell_started":
            body |= {"command": {"text": "make build"}, "execution": "foreground"}
        else:
            body |= {"stream": "output", "mode": "append"}
            body["content"] = {"text": f"line {row}\n"}
        entries.append(client_test_models.lead_pane_entry(str(row), kind, body))
    page = {"items": entries, "oldest_cursor": rows[0][0], "has_more": has_more}
    return json.dumps(page).encode()


def test_pane_without_its_page_connects_again(monkeypatch: pytest.MonkeyPatch) -> None:
    """A failed page read does not start the stream, so the pane connects again later."""
    assert _connected(monkeypatch, None) is None


def test_pane_with_its_entry_page_connects(monkeypatch: pytest.MonkeyPatch) -> None:
    """A pane with its snapshot and its page follows the stream."""
    assert _connected(monkeypatch, PAGE) is not None


def test_pane_reads_an_older_command_start(monkeypatch: pytest.MonkeyPatch) -> None:
    """The newest page holds only output, so the pane reads back until it has the start of the command."""
    output_rows = [(NEWEST_ROW - 1, "shell_output"), (NEWEST_ROW, "shell_output")]
    newest = _shell_page(output_rows, has_more=True)
    older_path = test_client_loading.load_http().SESSION_OLDER_ENTRIES_PATH % (SESSION_ID, CURSOR, NEWEST_ROW - 1)
    older = _shell_page([(1, "shell_started")], has_more=True)

    pane = _connected(monkeypatch, newest, {older_path: older})

    assert pane is not None
    assert [shell.output for shell in pane.model.feed()] == ["line 2\nline 3\n"]

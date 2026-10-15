# Copyright (c) 2026 Zhambyl Yermagambet
"""A pane reads an older entry page only when its paint can show an item of that page.

A pane read older pages until each command part had its start. In a session
with many commands at the same time, almost each page starts with a part of a
command that started in the page before it. So each connect read twenty-one
pages, and the scoreboard, which shows no feed item, read them too.
"""

from __future__ import annotations

import json
from typing import TYPE_CHECKING

from tests import client_test_models, test_client_loading

if TYPE_CHECKING:
    import pytest

SESSION_ID = "session-older-pages"
CURSOR = 9
WIDTH = 80
# The newest page, and the older page with the start of a command.
BOTH_PAGES = 2
SNAPSHOT = json.dumps({
    "cursor": CURSOR, "session": {"session_id": SESSION_ID, "lead_actor_id": "lead"}, "actors": [],
}).encode()


class _Daemon:
    """Reply to each read with a fixed document, and keep each path that was read."""

    def __init__(self, replies: dict[str, bytes]) -> None:
        self.replies = replies
        self.reads: list[str] = []

    def get(self, path: str, *_arguments: object) -> bytes | None:
        """Read one fixed reply.

        Returns:
            The reply of the path, or None.

        """
        self.reads.append(path)
        return self.replies.get(path)


class _NoSections:
    """Give the pane no extension sections, and ask the daemon nothing."""

    def current(self, _width: int) -> object:
        """Return no sections.

        Returns:
            An empty sections reply.

        """
        return test_client_loading.load_shared("_model_terminal").PaneSectionsReply()


def _command(row: int, shell_id: str, output_lines: int | None = None) -> client_test_models.JsonValue:
    """Make the start of a command, or a part with lines of its output.

    Returns:
        The entry document.

    """
    if output_lines is None:
        body: dict[str, client_test_models.JsonValue] = {
            "shell_id": shell_id, "command": {"text": "make"}, "execution": "foreground",
        }
        return client_test_models.lead_pane_entry(str(row), "shell_started", body)
    output = "".join(f"line {number}\n" for number in range(output_lines))
    body = {"shell_id": shell_id, "stream": "output", "mode": "append", "content": {"text": output}}
    return client_test_models.lead_pane_entry(str(row), "shell_output", body)


def _replies(output_lines: int) -> dict[str, bytes]:
    """Make a newest page with a message and a command, and a part of a command that started before the page.

    Returns:
        The reply of each path: the snapshot, the newest page, and the older page.

    """
    http = test_client_loading.load_http()
    said: dict[str, client_test_models.JsonValue] = {"role": "assistant", "content": {"text": "done"}}
    message = client_test_models.child_pane_entry("3", "message", said)
    late = _command(2, "build", output_lines=1)
    newest = [late, message, _command(4, "test"), _command(5, "test", output_lines)]
    return {
        http.SESSION_DATA_PATH % SESSION_ID: SNAPSHOT,
        http.SESSION_ENTRIES_PATH % (SESSION_ID, CURSOR): json.dumps(
            {"items": newest, "oldest_cursor": 2, "has_more": True},
        ).encode(),
        http.SESSION_OLDER_ENTRIES_PATH % (SESSION_ID, CURSOR, 2): json.dumps(
            {"items": [_command(1, "build")], "oldest_cursor": 1, "has_more": False},
        ).encode(),
    }


def _entry_reads(monkeypatch: pytest.MonkeyPatch, kind: str, output_lines: int) -> int:
    """Connect one pane, and count its entry page reads.

    Returns:
        The count of entry page reads.

    """
    connection = test_client_loading.load_shared("_pane_connection")
    daemon = _Daemon(_replies(output_lines))
    monkeypatch.setenv("COLUMNS", str(WIDTH))
    monkeypatch.setattr(connection._daemon, "get", daemon.get)  # noqa: SLF001 -- Count the daemon reads.
    pane = test_client_loading.load_shared("terminal_pane").Pane(kind, SESSION_ID, _NoSections())
    assert connection.connect(pane, "127.0.0.1", 1, SESSION_ID)
    return sum(1 for path in daemon.reads if "/entries" in path)


def test_full_paint_reads_no_older_page(monkeypatch: pytest.MonkeyPatch) -> None:
    """A mirror reads an older command start only while its paint shows each item that it has.

    Each item of an older page is older than each item of the newest page, and
    a command that fills the scrollback hides all of them.
    """
    scrollback = test_client_loading.load_shared("_render_styles").SCROLLBACK_ROWS
    assert _entry_reads(monkeypatch, "mirror", output_lines=1) == BOTH_PAGES
    assert _entry_reads(monkeypatch, "mirror", output_lines=scrollback) == 1


def test_scoreboard_reads_only_the_newest_page(monkeypatch: pytest.MonkeyPatch) -> None:
    """The scoreboard shows no feed item, so it reads no older command start."""
    assert _entry_reads(monkeypatch, "scoreboard", output_lines=1) == 1

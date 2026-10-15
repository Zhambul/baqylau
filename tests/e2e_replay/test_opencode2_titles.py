# Copyright (c) 2026 Zhambyl Yermagambet
"""Show the title that OpenCode2 gives for a session."""

from __future__ import annotations

import json
from typing import TYPE_CHECKING

from domain.ids import SessionId
from tests.e2e_replay import opencode2_replay_support as replay_support

if TYPE_CHECKING:
    from pathlib import Path

EVENT = "event"
OLD_TITLE = "Old native title"
NEW_TITLE = "Title the person typed in the TUI"


# Harness limit: opencode2 only. Only OpenCode2 gives the native title in each record.
def test_tui_rename_of_titled_session_shows(tmp_path: Path) -> None:
    """Show a rename in the TUI of a session that already had a title when Baqylau first saw it.

    A resumed session, or a session that the person opens from the TUI list,
    has a title in its first record. That title must not hide a later rename.
    """
    session_id = "ses_titledResume"
    lines = _renamed(replay_support.fixture_lines("audit_opencode2_greeting.jsonl", session_id), session_id)

    replayed = replay_support.replay(tmp_path, session_id, lines, hook=0)

    state = replayed.application.session_data.read(SessionId(session_id))
    assert state is not None
    assert state.session is not None
    assert state.session.title == NEW_TITLE


def _renamed(lines: list[str], session_id: str) -> list[str]:
    """Give each record an old title, and add a rename in the TUI.

    Returns:
        The records with the rename at the end.

    """
    renamed = json.loads(_titled(lines[-1], NEW_TITLE))
    created = renamed[EVENT]["created"] + 1000
    renamed[EVENT] = {
        "id": "evt_renamedByPerson",
        "type": "session.renamed",
        "created": created,
        "data": {"sessionID": session_id, "title": NEW_TITLE},
    }
    return [*(_titled(line, OLD_TITLE) for line in lines), json.dumps(renamed)]


def _titled(line: str, title: str) -> str:
    record = json.loads(line)
    record["session"]["title"] = title
    return json.dumps(record)

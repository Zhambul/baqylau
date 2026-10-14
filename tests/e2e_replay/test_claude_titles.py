# Copyright (c) 2026 Zhambyl Yermagambet
"""Replay the session titles that Claude Code writes in its transcript."""

from terminal.models.values import SESSION_WINDOW_TAG
from tests import fake_terminal
from tests.e2e_replay.audit_replay_support import replay
from tests.harness_names import CLAUDE_CODE_HARNESS

WINDOW = "claude-window"
AUTOMATIC_TITLE = "Slack thread discussion"
CUSTOM_TITLE = "debug-balance-issue"


# Harness limit: claude_code only. Only Claude Code writes the same title record again.
def test_tab_title_follows_the_session_title() -> None:
    """Rename the tab one time for each new session title.

    Claude Code writes the same title records again during a session. It also
    writes the automatic title again after the user gives the session a name.
    The name has precedence, so the tab must keep it.
    """
    terminal = fake_terminal.FakeTerminal(
        windows=(fake_terminal.window(WINDOW, tags={SESSION_WINDOW_TAG: "session-one"}),),
    )
    replay("audit_claude_titles.jsonl", CLAUDE_CODE_HARNESS, "transcript", terminal=terminal)
    assert terminal.renamed_tabs == [(WINDOW, AUTOMATIC_TITLE), (WINDOW, CUSTOM_TITLE)]

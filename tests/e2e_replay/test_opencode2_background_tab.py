# Copyright (c) 2026 Zhambyl Yermagambet
"""Give the window back to an OpenCode2 tab that the terminal shows again while it works."""

from __future__ import annotations

import json
from typing import TYPE_CHECKING

from domain.ids import SessionId
from terminal.adapter import TerminalAdapter
from terminal.panes.reaction_thread import PaneReactionThread
from tests import http_test_assets
from tests.e2e_replay import opencode2_replay_support as replay_support, opencode2_support

if TYPE_CHECKING:
    from pathlib import Path

    import pytest

    from tests.http_test_pane_models import RunningDaemon
    from tests.provider_graph import ProviderGraph

PROCESS_ID = 515151
FIRST = "ses_tabOne"
SECOND = "ses_tabTwo"


# Harness limit: opencode2 only. One OpenCode2 TUI process shows several sessions in tabs.
def test_tab_shown_again_gets_its_window_back(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Tag the window again with a session that the TUI shows again before its turn ends.

    The first tab works while the person shows the second tab, so the native
    plugin keeps the run of the first session, the window names the second
    session, and the panes of the first session stay open. When the person
    shows the first tab again, the plugin detaches the idle second session,
    and it starts a new run of the first session. That run must give the
    window back to the first session, or its controls find no terminal.
    """
    replay_support.keep_terminal_process(monkeypatch, PROCESS_ID)
    graph = opencode2_support.application(tmp_path, PROCESS_ID)
    with http_test_assets.running_server(graph) as server:
        tui = _Tui(tmp_path, graph, server)
        tui.show(FIRST, "run-first")
        tui.start_turn(FIRST, "run-first")
        tui.show(SECOND, "run-second")
        tui.terminal_hook(SECOND, "baqylau.terminal.detached", "run-second")
        tui.show(FIRST, "run-first-again")
    assert tui.window_of(FIRST) == opencode2_support.WINDOW


class _Tui:
    """Write native records, and send their hooks as the native plugin of one TUI does."""

    def __init__(self, directory: Path, graph: ProviderGraph, server: RunningDaemon) -> None:
        self.directory = directory
        self.graph = graph
        self.server = server

    def show(self, session: str, run: str) -> None:
        """Show a session in the TUI."""
        self.terminal_hook(session, "baqylau.terminal.attached", run)

    def start_turn(self, session: str, run: str) -> None:
        """Start a turn of a session: the native log gets its start, and the plugin sends it as a hook."""
        lines = _fixture(session)[:2]
        started = json.loads(lines[-1])
        self._send(session, lines[:1], {**started, "terminal_run": run})

    def terminal_hook(self, session: str, event_type: str, run: str) -> None:
        """Send a record of the native plugin that names a run of the session in the terminal."""
        event = {"id": f"baqylau:{event_type}:{run}", "type": event_type, "data": {"sessionID": session}}
        native_session = json.loads(_fixture(session)[0])["session"]
        record = {"event": event, "session": native_session, "root_id": session}
        self._send(session, [], {**record, "terminal_run": run})

    def window_of(self, session: str) -> str | None:
        """Read the window that shows a session, as the controls find it.

        Returns:
            The window, or None when no window names the session.

        """
        return self.graph.provider("terminal", TerminalAdapter).window_for_session(SessionId(session))

    def _send(self, session: str, lines: list[str], record: dict[str, object]) -> None:
        """Write the lines and the record to the native log, then send the record as a hook."""
        hook = json.dumps(record)
        with (self.directory / f"{session}.jsonl").open("a", encoding="utf-8") as log:
            log.writelines(f"{line}\n" for line in (*lines, hook))
        replay_support.register(self.server, hook, PROCESS_ID)
        for _ in range(2):
            opencode2_support.drain(self.graph)
            self.graph.provider("pane_reaction", PaneReactionThread).flush()


def _fixture(session: str) -> list[str]:
    return replay_support.fixture_lines("audit_opencode2_greeting.jsonl", session)

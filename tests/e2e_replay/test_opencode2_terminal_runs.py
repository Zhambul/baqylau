# Copyright (c) 2026 Zhambyl Yermagambet
"""Run an OpenCode2 session again when its terminal shows it again."""

from __future__ import annotations

import json
from http import HTTPStatus
from typing import TYPE_CHECKING

from domain import event_session, ids as domain_ids
from tests import http_test_assets, http_test_controls, http_test_preferences, storage_reads
from tests.e2e_replay import opencode2_replay_support as replay_support, opencode2_support

if TYPE_CHECKING:
    from pathlib import Path

    import pytest

    from tests.http_test_pane_models import RunningDaemon
    from tests.provider_graph import ProviderGraph

SESSION_ID = "ses_terminalRuns"
PROCESS_ID = 424242
ENCODING = "utf-8"
TERMINAL_RUN = "terminal_run"
# The log starts the session, and each time that the terminal shows it starts one run.
SESSION_STARTS = 3


# Harness limit: opencode2 only. One OpenCode2 terminal process can show several sessions, one after another.
def test_session_shown_again_runs_again(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Start a new run when the terminal shows the session again.

    The terminal process stays the same, so the process and the window cannot
    name the second run. The native plugin names each time that a terminal
    shows the session, and the hooks of that time carry the name.
    """
    replay_support.keep_terminal_process(monkeypatch, PROCESS_ID)
    terminal = _Terminal(tmp_path)
    with http_test_assets.running_server(terminal.application) as server:
        terminal.server = server
        terminal.show("run-one", terminal.first)
        terminal.show("run-one", terminal.first)
        terminal.leave("run-one")
        assert terminal.state() == "finished"

        terminal.show("run-two", [_second_turn(line) for line in terminal.first])
        entries = http_test_controls.get(server, f"/sessionData/{SESSION_ID}/entries").body.raw.decode()

    assert terminal.state() == "running"
    assert "Second answer" in entries
    assert _session_starts(terminal.application) == SESSION_STARTS


class _Terminal:
    """Write native records, and send their hooks as one terminal of the native plugin does."""

    server: RunningDaemon

    def __init__(self, directory: Path) -> None:
        self.application = opencode2_support.application(directory)
        self.log = directory / f"{SESSION_ID}.jsonl"
        self.first = replay_support.fixture_lines("audit_opencode2_greeting.jsonl", SESSION_ID)
        self.session = json.loads(self.first[0])["session"]

    def show(self, run: str, turn: list[str]) -> None:
        """Show the session in the terminal, and run one turn in it."""
        self._hook(self._terminal_record("baqylau.terminal.attached", run))
        self._append(turn)
        last = json.loads(turn[-1])
        last[TERMINAL_RUN] = run
        self._hook(last)
        opencode2_support.drain(self.application)
        opencode2_support.drain(self.application)

    def leave(self, run: str) -> None:
        """Show another session in the terminal."""
        self._hook(self._terminal_record("baqylau.terminal.detached", run))
        opencode2_support.drain(self.application)

    def state(self) -> str:
        """Read the state of the session.

        Returns:
            The lifecycle state.

        """
        state = self.application.session_data.read(domain_ids.SessionId(SESSION_ID))
        assert state is not None
        assert state.session is not None
        return str(state.session.state)

    def _terminal_record(self, event_type: str, run: str) -> dict[str, object]:
        record = {
            "event": {"id": f"baqylau:{event_type}:{run}", "type": event_type, "data": {"sessionID": SESSION_ID}},
            "session": self.session,
            "root_id": SESSION_ID,
            TERMINAL_RUN: run,
        }
        self._append([json.dumps(record)])
        return record

    def _append(self, lines: list[str]) -> None:
        with self.log.open("a", encoding=ENCODING) as log:
            log.writelines(f"{line}\n" for line in lines)

    def _hook(self, record: dict[str, object]) -> None:
        headers = {
            "X-Baqylau-Terminal-Window": opencode2_support.WINDOW,
            "X-Baqylau-Client-Process": str(PROCESS_ID),
        }
        payload = json.dumps(record).encode()
        status, _body = http_test_preferences.post_hook(self.server, "opencode2", payload, headers)
        assert status == HTTPStatus.OK


def _second_turn(line: str) -> str:
    return line.replace("evt_", "evt2_").replace("msg_", "msg2_").replace('"Hi"', '"Second answer"')


def _session_starts(application: ProviderGraph) -> int:
    events = storage_reads.page_from(application.canonical_events, 0, storage_reads.MAX_PAGE)
    return sum(isinstance(event.payload, event_session.SessionStarted) for event in events)

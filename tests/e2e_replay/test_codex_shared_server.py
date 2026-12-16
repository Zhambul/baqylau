# Copyright (c) 2026 Zhambyl Yermagambet
"""Replay Codex hooks from two clients of one server."""

import json
from dataclasses import replace
from datetime import datetime
from pathlib import Path
from unittest.mock import Mock

import pytest

from domain.ids import SessionId, WindowId
from engine.interpret import liveness
from harness.impl.codex.hooks import owners
from harness.impl.codex.hooks.gateway import CodexHookGateway
from harness.models.hooks import HarnessHookRequest
from terminal.models.values import WindowProcess
from tests.e2e_replay.test_codex_session_runs import _drain, _running
from tests.fake_terminal import FakeTerminal, window
from tests.provider_graph import ProviderGraph

SERVER = 990000
FIRST = 990001
SECOND = 990002


def _request(directory: Path, session: str, minute: int, event: str = "SessionStart") -> HarnessHookRequest:
    timestamp = f"2026-10-13T10:{minute:02d}:05Z"
    path = directory / f"rollout-2026-10-13T10-{minute:02d}-05-{session}.jsonl"
    header = {"id": session, "cwd": str(directory), "timestamp": timestamp}
    path.write_text(json.dumps({"type": "session_meta", "payload": header}) + "\n", encoding="utf-8")
    payload = {"session_id": session, "cwd": str(directory), "hook_event_name": event, "transcript_path": str(path)}
    return HarnessHookRequest(json.dumps(payload).encode(), WindowId("1"), SERVER, None, None)


def _gateway(
    monkeypatch: pytest.MonkeyPatch, directory: Path, *, gap: int = 60, resume: str | None = None,
) -> CodexHookGateway:
    terminal = FakeTerminal()
    processes = {}
    for number, pid in enumerate((FIRST, SECOND), 1):
        arguments = ("resume", resume) if pid == SECOND and resume else ()
        command = WindowProcess(pid, ("/bin/codex", *arguments))
        terminal.windows_on_screen.append(replace(window(number), processes=(command,)))
        processes[pid] = Mock()
        processes[pid].cwd.return_value = str(directory)
        processes[pid].create_time.return_value = (
            datetime.fromisoformat("2026-10-13T10:00:00Z").timestamp() + (number - 1) * gap
        )
    processes[SERVER] = Mock()
    processes[SERVER].cmdline.return_value = ["codex", "app-server", "--managed-daemon"]
    monkeypatch.setattr(owners, "psutil", Mock(Process=processes.__getitem__))
    return CodexHookGateway(terminal)


def test_codex_shared_server_keeps_both_clients(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Keep the two sessions in their own windows after more hooks arrive."""
    monkeypatch.setattr(liveness.ProcessProbe, "alive", lambda *_args: True)
    application = ProviderGraph()
    gateway = _gateway(monkeypatch, tmp_path)
    for request in (
        _request(tmp_path, "one", 0),
        _request(tmp_path, "two", 1),
        _request(tmp_path, "two", 1, "PreToolUse"),
    ):
        application.raw_events.record(gateway.receive_hook(request).raw_events)
        _drain(application)
    assert set(_running(application)) == {"one", "two"}
    for session, number, pid in (("one", "1", FIRST), ("two", "2", SECOND)):
        stored = application.sessions.find(SessionId(session))
        assert stored is not None
        assert (stored.terminal_window_id, stored.harness_process_id) == (number, pid)


def test_codex_shared_server_rejects_ambiguous_clients(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Discard the server window when two clients match."""
    gateway = _gateway(monkeypatch, tmp_path, gap=2)
    (event,) = gateway.receive_hook(_request(tmp_path, "two", 0)).raw_events
    assert event.terminal_window_id is None
    assert event.harness_process_id is None


def test_codex_shared_server_prefers_explicit_resume(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Use the resume target even if the original client still runs."""
    gateway = _gateway(monkeypatch, tmp_path, resume="one")
    (event,) = gateway.receive_hook(_request(tmp_path, "one", 0)).raw_events
    assert (event.terminal_window_id, event.harness_process_id) == ("2", SECOND)

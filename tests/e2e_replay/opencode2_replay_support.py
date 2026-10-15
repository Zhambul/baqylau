# Copyright (c) 2026 Zhambyl Yermagambet
"""Replay OpenCode2 native logs through the real hook endpoint and reader."""

from __future__ import annotations

from dataclasses import dataclass
from http import HTTPStatus
from pathlib import Path
from typing import TYPE_CHECKING

from engine.interpret import liveness
from harness.hooks import gateway as hook_gateway
from tests import http_test_assets, http_test_controls, http_test_preferences
from tests.e2e_replay import opencode2_support
from tests.provider_graph import ProviderGraph

if TYPE_CHECKING:
    import pytest

    from tests.http_test_pane_models import RunningDaemon

FIXTURES = Path(__file__).parents[1] / "e2e" / "fixtures"
FIXTURE_SESSION = "session-one"
ENCODING = "utf-8"


@dataclass(frozen=True)
class Replay:
    """Hold an application that read one native log, and the feed of its session."""

    application: ProviderGraph
    entries: str


def fixture_lines(name: str, session_id: str) -> list[str]:
    """Read one native log fixture for a root session.

    Returns:
        The native records, one JSON document each.

    """
    return (FIXTURES / name).read_text(encoding=ENCODING).replace(FIXTURE_SESSION, session_id).splitlines()


def replay(directory: Path, session_id: str, lines: list[str], *, hook: int = -1) -> Replay:
    """Write a native log, register it with one record (the last record if no other), and read it.

    Returns:
        The application and the feed of the session as the API sends it.

    """
    with (directory / f"{session_id}.jsonl").open("w", encoding=ENCODING) as log:
        log.writelines(f"{line}\n" for line in lines)
    provider_graph = opencode2_support.application(directory)
    with http_test_assets.running_server(provider_graph) as server:
        register(server, lines[hook])
        opencode2_support.drain(provider_graph)
        opencode2_support.drain(provider_graph)
        entries = http_test_controls.get(server, f"/sessionData/{session_id}/entries").body.raw.decode()
    return Replay(provider_graph, entries)


def register(server: RunningDaemon, record: str, process_id: int | None = None) -> None:
    """Send one native record as a hook of the test terminal, and of its TUI process when it is given."""
    headers = {"X-Baqylau-Terminal-Window": opencode2_support.WINDOW}
    if process_id is not None:
        headers["X-Baqylau-Client-Process"] = str(process_id)
    status, _body = http_test_preferences.post_hook(server, "opencode2", record.encode(), headers)
    assert status == HTTPStatus.OK


def keep_terminal_process(monkeypatch: pytest.MonkeyPatch, process_id: int) -> None:
    """Keep one test terminal process alive, and let a hook name it as its process."""
    monkeypatch.setattr(liveness, "process_alive", lambda alive_id, _name: alive_id == process_id)
    monkeypatch.setattr(liveness, "process_is_alive", lambda alive_id: alive_id == process_id)
    monkeypatch.setattr(hook_gateway, "nearest_ancestor_named", lambda _name, from_process_id=None: from_process_id)

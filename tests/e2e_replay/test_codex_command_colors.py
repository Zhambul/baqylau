# Copyright (c) 2026 Zhambyl Yermagambet
"""Keep Codex tab colors current without reading known command history again."""

from unittest.mock import Mock

import pytest

from engine.interpret.loop import Interpreter
from harness.impl.codex.canonical import translator_history_search, translator_recovery
from tests.e2e_replay import command_color_support
from tests.e2e_replay.audit_replay_support import command_inputs
from tests.provider_graph import ProviderGraph

WAITING_INDEX = 5
RESULT_INDEX = 7
TERMINATED_EXIT = -15
# Each search of the earlier rollout for a call or a process.
HISTORY_SCANS = (
    (translator_recovery, "backward_lines"),
    (translator_history_search, "call_lines"),
    (translator_history_search, "process_shell_call"),
)


# Harness limit: codex only. Replay a native command completion and a yielded background command.
@pytest.mark.parametrize("restart_index", [None, 3, 6])
@pytest.mark.parametrize("filename", ["audit_codex_command_colors.jsonl", "audit_codex_native_command_colors.jsonl"])
@pytest.mark.parametrize(("exit_code", "output"), [(0, "done"), (TERMINATED_EXIT, "")])
def test_command_results_do_not_scan_old_history(
    monkeypatch: pytest.MonkeyPatch, restart_index: int | None, filename: str, exit_code: int, output: str,
) -> None:
    """Known commands reach the display without a full rollout scan."""
    scans = _watch_history_scans(monkeypatch)
    application = ProviderGraph()
    tabs = command_color_support.record_colors(application)
    for index, record in enumerate(command_inputs(filename)):
        if index == restart_index:
            application = ProviderGraph()
            tabs = command_color_support.record_colors(application)
        application.raw_events.record((
            command_color_support.completion_result(record, exit_code, output)
            if index == RESULT_INDEX else record,
        ))
        application.provider("interpreter", Interpreter).tick()
        application.reaction_loop.tick()
        if index == WAITING_INDEX:
            command_color_support.check_color(application, tabs, "awaiting_background", "#61afef")
    command_color_support.check_color(application, tabs, "awaiting_response", "#98c379")
    if restart_index is None:
        assert not any(scan.called for scan in scans)


def _watch_history_scans(monkeypatch: pytest.MonkeyPatch) -> list[Mock]:
    scans: list[Mock] = []
    for module, name in HISTORY_SCANS:
        scan = Mock(wraps=getattr(module, name))
        monkeypatch.setattr(module, name, scan)
        scans.append(scan)
    return scans

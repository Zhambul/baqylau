# Copyright (c) 2026 Zhambyl Yermagambet
"""Read the OpenCode2 replay log only after its hooks are written."""

from __future__ import annotations

import time
from typing import TYPE_CHECKING

from app import injection, provider_harness_sessions
from domain.ids import SessionId
from harness.hooks.recorder import OrderedHookRecorder, RawEventWriter
from tests import foundation_test_events, http_test_assets
from tests.e2e_replay import opencode2_replay_support as replay_support, opencode2_support

if TYPE_CHECKING:
    from collections.abc import Sequence
    from pathlib import Path

    from harness.models.raw_events import RawEvent
    from tests.provider_graph import ProviderGraph

SESSION_ID = "ses_lateHook"
# Longer than the interpreter ticks of a drain that has nothing to read.
LATE_SECONDS = 0.3


class _LateWriter:
    """Write each hook delivery late, as a slow writer thread does under load."""

    def __init__(self, raw_event_writer: RawEventWriter) -> None:
        self.raw_events = raw_event_writer

    def record(self, raw_events: Sequence[RawEvent]) -> None:
        time.sleep(LATE_SECONDS)
        self.raw_events.record(raw_events)


def _write_hooks_late(graph: ProviderGraph) -> None:
    late_recorder = OrderedHookRecorder(_LateWriter(graph.raw_events), foundation_test_events.RecordingAudit())
    injection.seed(graph.instances, provider_harness_sessions.hook_recorder, late_recorder)


# Harness limit: opencode2 only. The helper replays OpenCode2 native logs through the hook endpoint.
def test_drain_waits_for_a_late_hook_write(tmp_path: Path) -> None:
    """The hook endpoint replies before the hook is written, so the drain waits for the write."""
    lines = replay_support.fixture_lines("audit_opencode2_greeting.jsonl", SESSION_ID)
    log = tmp_path / f"{SESSION_ID}.jsonl"
    log.write_text("\n".join((*lines, "")), encoding="utf-8")
    graph = opencode2_support.application(tmp_path)
    _write_hooks_late(graph)
    with http_test_assets.running_server(graph) as server:
        replay_support.register(server, lines[-1])
        opencode2_support.drain(graph)
    assert graph.sessions.find(SessionId(SESSION_ID)) is not None

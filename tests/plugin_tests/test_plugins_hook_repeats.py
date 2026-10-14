# Copyright (c) 2026 Zhambyl Yermagambet
"""Keep each hook delivery, also when Claude Code sends the same bytes again."""

from __future__ import annotations

from typing import TYPE_CHECKING

from domain import event_telemetry, ids as domain_ids
from harness.impl.claude_code.hooks import gateway as claude_hooks
from harness.impl.codex.hooks import gateway as codex_hooks
from tests.plugin_tests import support_hooks, support_runtime, support_storage, vocabulary as fixture

if TYPE_CHECKING:
    from pathlib import Path

    import pytest


HOOK_PROCESSES = (101, 102)
PRE_COMPACT = (
    b'{"session_id":"claude-session","transcript_path":"/work/claude.jsonl","cwd":"/work",'
    b'"prompt_id":"prompt-one","hook_event_name":"PreCompact","trigger":"auto","custom_instructions":null}'
)


def test_same_bytes_from_two_hooks_are_two_events(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """Keep two compactions of one prompt, which Claude Code reports with the same bytes.

    The hook client sends each delivery one time, from its own process.
    """
    monkeypatch.setenv(fixture.BAQYLAU_DATA_DIR_ENV, tmp_path.as_posix())
    for client_process_id in HOOK_PROCESSES:
        support_hooks.deliver_hook(claude_hooks.ClaudeHookGateway(), PRE_COMPACT, client_process_id=client_process_id)

    runtime, interpreter = support_runtime.interpreting_runtime(tmp_path / fixture.MAIN_DB_PATH)
    interpreter.tick()
    session_id = domain_ids.SessionId(fixture.CLAUDE_SESSION_ID)
    assert len(runtime.raw_event_audits.audits_for_session(session_id)) == len(HOOK_PROCESSES)
    compactions = support_storage.stored_payloads(runtime, session_id, event_telemetry.CompactionStarted)
    assert len(compactions) == len(HOOK_PROCESSES)


def test_same_codex_hook_bytes_are_two_events() -> None:
    """Keep both PreCompact hooks of one Codex turn, which have the same bytes."""
    payload = (
        b'{"session_id":"codex-session","transcript_path":"/work/rollout.jsonl","cwd":"/work",'
        b'"hook_event_name":"PreCompact","turn_id":"turn-one","trigger":"auto"}'
    )
    gateway = codex_hooks.CodexHookGateway()
    responses = [
        gateway.receive_hook(support_hooks.hook_request(payload, client_process_id=client_process_id))
        for client_process_id in HOOK_PROCESSES
    ]
    raw_event_ids = {response.raw_events[0].raw_event_id for response in responses}
    assert len(raw_event_ids) == len(HOOK_PROCESSES)

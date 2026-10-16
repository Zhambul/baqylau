# Copyright (c) 2026 Zhambyl Yermagambet
"""Give the completion of a child's background call to the child, also when a fork copied the call."""

from __future__ import annotations

import json
from typing import TYPE_CHECKING

from domain import ids as domain_ids
from harness.impl.claude_code.canonical import transcript_sources
from harness.impl.claude_code.canonical.transcript_event_source import ClaudeTranscriptRawEventSource
from harness.models import raw_events

if TYPE_CHECKING:
    from pathlib import Path

    import pytest

ENCODING = "utf-8"
SESSION_ID = "11111111-2222-3333-4444-555555555555"
LEAD_ACTOR_ID = domain_ids.ActorId(f"{SESSION_ID}:lead")
BUILDER = "abuilder"
BACKGROUND_CALL = (
    '{"type":"assistant","uuid":"background-call","isSidechain":true,"agentId":"%s","message":'
    '{"id":"response-one","role":"assistant","content":[{"type":"tool_use","id":"call-background",'
    '"name":"Bash","input":{"command":"sleep 5","run_in_background":true}}],"stop_reason":"tool_use"}}\n'
)
SPAWN_RESULT = (
    '{"type":"user","uuid":"fork-prompt","isSidechain":true,"agentId":"afork","message":{"role":"user",'
    '"content":[{"type":"tool_result","tool_use_id":"call-fork","content":"Fork started"}]}}\n'
)
COMPLETION = (
    "<task-notification>\n<task-id>bshell</task-id>\n<tool-use-id>call-background</tool-use-id>\n"
    "<status>completed</status>\n<summary>Background command completed (exit code 0)</summary>\n"
    "</task-notification>"
)
COMPLETION_LINE = json.dumps({
    "type": "queue-operation", "operation": "enqueue", "sessionId": SESSION_ID, "content": COMPLETION,
}) + "\n"


def test_fork_copy_keeps_the_child_owner(tmp_path: Path) -> None:
    """Read the completion in the lead transcript as an event of the child that made the call.

    The fork transcript starts with a copy of the child's history, and the
    copy has the background call too. The copy is not work of the fork, so the
    child is the only owner. Before, the two owners stopped the lead transcript
    for good.
    """
    lead = tmp_path / f"{SESSION_ID}.jsonl"
    subagents = tmp_path / SESSION_ID / "subagents"
    subagents.mkdir(parents=True)
    _write(subagents / f"agent-{BUILDER}.jsonl", BACKGROUND_CALL % BUILDER)
    _write(subagents / f"agent-{BUILDER}.meta.json", '{"agentType":"general-purpose"}')
    _write(subagents / "agent-afork.jsonl", BACKGROUND_CALL % "afork", SPAWN_RESULT)
    _write(subagents / "agent-afork.meta.json", '{"agentType":"fork","isFork":true,"toolUseId":"call-fork"}')
    _write(lead, COMPLETION_LINE)

    assert _completion_actors(lead) == [domain_ids.ActorId(BUILDER)]


def test_lead_call_reads_no_child(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Keep the completion of a call that the lead made with the lead, and read no child transcript.

    A call id is unique, so no child made the call of the lead. A fork has a
    copy of it, but the copy is not work of the fork.
    """
    lead = tmp_path / f"{SESSION_ID}.jsonl"
    subagents = tmp_path / SESSION_ID / "subagents"
    subagents.mkdir(parents=True)
    _write(subagents / "agent-afork.jsonl", BACKGROUND_CALL % "afork", SPAWN_RESULT)
    _write(subagents / "agent-afork.meta.json", '{"agentType":"fork","isFork":true,"toolUseId":"call-fork"}')
    _write(lead, BACKGROUND_CALL.replace('"isSidechain":true,', "") % "", COMPLETION_LINE)
    monkeypatch.setattr(transcript_sources, "tool_call_position", _no_child_read)

    assert _completion_actors(lead) == [LEAD_ACTOR_ID, LEAD_ACTOR_ID]


def test_child_without_sidecar_waits_not(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Give the completion to the child that made the call at once, also when its sidecar is not there."""
    lead = tmp_path / f"{SESSION_ID}.jsonl"
    subagents = tmp_path / SESSION_ID / "subagents"
    subagents.mkdir(parents=True)
    _write(subagents / f"agent-{BUILDER}.jsonl", BACKGROUND_CALL % BUILDER)
    _write(lead, COMPLETION_LINE)
    monkeypatch.setattr("harness.impl.claude_code.agent_sidecar.time.sleep", _no_wait)

    assert _completion_actors(lead) == [domain_ids.ActorId(BUILDER)]


def _completion_actors(lead: Path) -> list[domain_ids.ActorId]:
    context = raw_events.RawEventSourceContext(
        session_id=domain_ids.SessionId(SESSION_ID),
        lead_actor_id=LEAD_ACTOR_ID,
        actor_id=LEAD_ACTOR_ID,
        parent_actor_id=None,
        source_reference=str(lead),
    )
    return [raw_event.actor_id for raw_event in ClaudeTranscriptRawEventSource(context).read(None)]


def _no_child_read(*_arguments: object) -> None:
    message = "the source read a child transcript"
    raise AssertionError(message)


def _no_wait(_seconds: float) -> None:
    message = "the source waited for a sidecar"
    raise AssertionError(message)


def _write(path: Path, *lines: str) -> None:
    path.write_text("".join(lines), encoding=ENCODING)

# Copyright (c) 2026 Zhambyl Yermagambet
"""Give the completion of a child's background call to the child, also when a fork copied the call."""

from __future__ import annotations

import json
from typing import TYPE_CHECKING

from domain import ids as domain_ids
from harness.impl.claude_code.canonical.transcript_event_source import ClaudeTranscriptRawEventSource
from harness.models import raw_events

if TYPE_CHECKING:
    from pathlib import Path

ENCODING = "utf-8"
SESSION_ID = "11111111-2222-3333-4444-555555555555"
LEAD_ACTOR_ID = domain_ids.ActorId(f"{SESSION_ID}:lead")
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
    _write(subagents / "agent-abuilder.jsonl", BACKGROUND_CALL % "abuilder")
    _write(subagents / "agent-abuilder.meta.json", '{"agentType":"general-purpose"}')
    _write(subagents / "agent-afork.jsonl", BACKGROUND_CALL % "afork", SPAWN_RESULT)
    _write(subagents / "agent-afork.meta.json", '{"agentType":"fork","isFork":true,"toolUseId":"call-fork"}')
    completion = {"type": "queue-operation", "operation": "enqueue", "sessionId": SESSION_ID, "content": COMPLETION}
    _write(lead, json.dumps(completion), "\n")
    context = raw_events.RawEventSourceContext(
        session_id=domain_ids.SessionId(SESSION_ID),
        lead_actor_id=LEAD_ACTOR_ID,
        actor_id=LEAD_ACTOR_ID,
        parent_actor_id=None,
        source_reference=str(lead),
    )

    read = ClaudeTranscriptRawEventSource(context).read(None)

    assert [raw_event.actor_id for raw_event in read] == [domain_ids.ActorId("abuilder")]


def _write(path: Path, *lines: str) -> None:
    path.write_text("".join(lines), encoding=ENCODING)

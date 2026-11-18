# Copyright (c) 2026 Zhambyl Yermagambet
"""Start the assignment of a finished Claude Code subagent again when its lead resumes it.

A lead resumes a finished background subagent with a SendMessage call, and the
result of the call names the subagent (`resumedAgentId`). Before, nothing read
the key. The lead had no running assignment while the subagent worked, so its
tab showed that the lead waited for the person (live session ec3ffab7,
2026-11-18: four resumed subagents worked for 5 minutes on a green tab).
"""

from __future__ import annotations

import json
from dataclasses import replace
from typing import TYPE_CHECKING

from domain.event_actor import ActorAssignmentFinished, ActorAssignmentStarted
from harness.impl.claude_code.canonical.translator import ClaudeCanonicalTranslator
from tests.harness_names import CLAUDE_CODE_HARNESS
from tests.plugin_tests.support_events import payloads, raw_event

if TYPE_CHECKING:
    from domain.event_base import CanonicalEvent
    from harness.models.raw_events import RawEvent

PRE = "PreToolUse"
POST = "PostToolUse"
AGENT = "Agent"
SEND = "SendMessage"
AGENT_CALL = "toolu_01AgentCall"
SEND_CALL = "toolu_01SendCall"
SECOND_SEND_CALL = "toolu_01SendAgain"
CHILD = "a36a48fcc02528b72"
AGENT_INPUT = """
{"description": "first pass", "prompt": "Reply only with FIRST_PASS_DONE.",
 "subagent_type": "general-purpose", "run_in_background": true}
"""
LAUNCHED = f'{{"isAsync": true, "status": "async_launched", "agentId": "{CHILD}"}}'
SEND_INPUT = f'{{"to": "{CHILD}", "summary": "E2E resume", "message": "Run sleep 20."}}'
# The result keys of a live Claude Code 2.1.327 SendMessage call that resumed a finished subagent.
RESUMED = f"""
{{"success": true, "message": "Resuming agent a36a48f", "resumedAgentId": "{CHILD}",
 "revivedAgentId": "{CHILD}", "pin": {{"id": "{CHILD}", "name": "{CHILD}", "ref": "bc79de"}}}}
"""
# A message to a subagent that still runs waits for its next tool round, and resumes nothing.
QUEUED = f"""
{{"success": true, "message": "Message queued for delivery to {CHILD} at its next tool round.",
 "pin": {{"id": "{CHILD}", "name": "{CHILD}", "ref": "bc79de"}}}}
"""
FINISHED = json.dumps({
    "type": "queue-operation",
    "operation": "enqueue",
    "sessionId": "session",
    "content": (
        f"<task-notification>\n<task-id>{CHILD}</task-id>\n<tool-use-id>{AGENT_CALL}</tool-use-id>\n"
        '<status>completed</status>\n<summary>Agent "first pass" completed</summary>\n'
        "<result>FIRST_PASS_DONE</result>\n</task-notification>"
    ),
})
RESUME_RESULT = json.dumps({
    "type": "user",
    "uuid": "resume-result",
    "timestamp": "2026-11-18T10:32:39.170Z",
    "message": {"role": "user", "content": [{"tool_use_id": SEND_CALL, "type": "tool_result", "content": RESUMED}]},
    "toolUseResult": json.loads(RESUMED),
})


def test_a_resume_starts_the_assignment_again() -> None:
    """Start the assignment of the Agent call again after its finish, with a new fact at each resume."""
    translator, first = _launched_translator()

    resumes = [
        translator.translate(_hook(POST, call_id, SEND, SEND_INPUT, RESUMED))
        for call_id in (SEND_CALL, SECOND_SEND_CALL)
    ]

    starts = [start for translation in resumes for start in payloads(translation, ActorAssignmentStarted)]
    assert len(starts) == len(resumes)
    assert {start.payload.assignment_id for start in starts} == {first.payload.assignment_id}
    assert all(start.payload.by_assigner for start in starts)
    event_ids = {start.event_id for start in starts}
    assert len(event_ids) == len(starts)
    assert first.event_id not in event_ids


def test_hook_and_transcript_give_one_start() -> None:
    """Give the hook and the transcript result of one resume the same fact identity."""
    translator, _ = _launched_translator()
    translator.translate(_hook(PRE, SEND_CALL, SEND, SEND_INPUT))

    from_hook = payloads(
        translator.translate(_hook(POST, SEND_CALL, SEND, SEND_INPUT, RESUMED)),
        ActorAssignmentStarted,
    )
    from_transcript = payloads(translator.translate(_transcript_line(RESUME_RESULT, 2)), ActorAssignmentStarted)

    assert [start.event_id for start in from_transcript] == [from_hook[0].event_id]


def test_a_queued_message_starts_nothing() -> None:
    """Start no assignment for a message that waits for the next tool round of a running subagent."""
    translator, _ = _launched_translator()

    translation = translator.translate(_hook(POST, SEND_CALL, SEND, SEND_INPUT, QUEUED))

    assert payloads(translation, ActorAssignmentStarted) == []


def test_an_unknown_subagent_starts_nothing() -> None:
    """Start no assignment when no Agent call of the resumed subagent is known.

    An assignment that does not come from the Agent call would never finish,
    and the lead would wait for it with no end.
    """
    translation = ClaudeCanonicalTranslator().translate(_hook(POST, SEND_CALL, SEND, SEND_INPUT, RESUMED))

    assert payloads(translation, ActorAssignmentStarted) == []


def _launched_translator() -> tuple[ClaudeCanonicalTranslator, CanonicalEvent[ActorAssignmentStarted]]:
    """Return a translator that read the launch and the first finish of the subagent, and the first start.

    Returns:
        The translator and the start of the assignment.

    """
    translator = ClaudeCanonicalTranslator()
    launch = translator.translate(_hook(PRE, AGENT_CALL, AGENT, AGENT_INPUT))
    translator.translate(_hook(POST, AGENT_CALL, AGENT, AGENT_INPUT, LAUNCHED))
    finish = translator.translate(_transcript_line(FINISHED, 1))
    assert payloads(finish, ActorAssignmentFinished), "the first run of the subagent did not finish"
    return translator, payloads(launch, ActorAssignmentStarted)[0]


def _hook(hook_name: str, call_id: str, tool_name: str, tool_input: str, tool_response: str | None = None) -> RawEvent:
    document = {
        "hook_event_name": hook_name,
        "tool_use_id": call_id,
        "tool_name": tool_name,
        "tool_input": json.loads(tool_input),
    }
    if tool_response is not None:
        document["tool_response"] = json.loads(tool_response)
    return raw_event(document, harness=CLAUDE_CODE_HARNESS, source_type="hook", raw_event_id=f"{hook_name}-{call_id}")


def _transcript_line(line: str, position: int) -> RawEvent:
    event = raw_event(
        json.loads(line),
        harness=CLAUDE_CODE_HARNESS,
        source_type="transcript",
        raw_event_id=f"line-{position}",
    )
    return replace(event, source_position=str(position))

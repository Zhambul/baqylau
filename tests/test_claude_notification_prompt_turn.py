# Copyright (c) 2026 Zhambyl Yermagambet
"""Open the lead turn when Claude Code sends a task notification or a peer message to the model.

When the last subagent of a lead is done, Claude Code sends its notification to
the model at once, and the `UserPromptSubmit` hook of the notification comes
first. The transcript gives the notification of a subagent to the subagent, so
the lead turn opened only with the first reply. In the time between, the lead
showed as waiting for the person, but it thought (live, 2026-11-23: the
dashboard showed the session green for 18 s, and the reply has
`thinkingDurationMs: 17025`). The message of a subagent to its lead (a peer
message) opened its turn late too, and a Stop hook that came before the first
reply closed no turn (live, 2026-11-18, session ec3ffab7).
"""

import json
from dataclasses import replace

from domain import event_conversation
from harness.impl.claude_code.canonical.prompt_turns import prompt_turn_id
from harness.impl.claude_code.canonical.translator import ClaudeCanonicalTranslator
from harness.impl.claude_code.ids import ClaudeCodePromptId
from harness.models.raw_events import RawEvent
from tests import (
    canonical_sessiondata_actor_access as actor_access,
    canonical_sessiondata_fixtures as session_fixtures,
    canonical_sessiondata_folding as folding,
    canonical_sessiondata_values as session_values,
)
from tests.canonical_sessiondata_components import domain as session_domain
from tests.harness_names import CLAUDE_CODE_HARNESS
from tests.plugin_tests import vocabulary as fixture
from tests.plugin_tests.support_events import payloads, raw_event

PROMPT_ID = "8adba30b-2288-4601-a3c4-b26930d46277"
NOTIFICATION = (
    "<task-notification>\n<task-id>afd395e776edb3999</task-id>\n"
    "<tool-use-id>toolu_016nSWh6vX361obQBdb5tvvL</tool-use-id>\n<status>completed</status>\n"
    '<summary>Agent "Hooks read like handlers: mapped" finished</summary>\n'
    "<result>All 15 modules are changed or checked.</result>\n</task-notification>"
)
PEER_MESSAGE = '<agent-message from="ac1fae2ce84c5a4f6">\nQuestion on the operation map of two modules.'
# The keys of the live hook of the notification, with a short folder and result.
NOTIFICATION_HOOK = json.dumps({
    "session_id": fixture.SESSION_ONE_ID, "transcript_path": "/work/project/session.jsonl", "cwd": "/work/project",
    "prompt_id": PROMPT_ID, "permission_mode": "bypassPermissions", "hook_event_name": "UserPromptSubmit",
    "prompt": NOTIFICATION,
})
# The keys of the live first text reply of the lead, with a short text and usage.
FIRST_REPLY = json.dumps({
    "parentUuid": "e82915ef-390e-47f2-8247-aaeafbe114af", "isSidechain": False,
    "message": {
        "model": "claude-opus-5-5", "id": "msg_011ChKMTxPSxDMBsrhvfsj2c", "type": "message", "role": "assistant",
        "content": [{"type": "text", "text": "Agent 2 is done. I review its changes."}], "container": None,
        "stop_reason": "tool_use", "stop_sequence": None, "stop_details": None,
        "usage": {"input_tokens": 4, "output_tokens": 2229}, "diagnostics": None, "context_management": None,
    },
    "requestId": "req_011ChKMTx6M5b8Q27UsiTqzF", "type": "assistant", "uuid": "1672138e-5e41-41fd-b962-bf8ddc62e4b1",
    "timestamp": "2026-11-23T06:03:43.393Z", "effort": "xhigh", "perTurnEffort": "xhigh", "madeBy": "model",
    "userType": "external", "entrypoint": "cli", "cwd": "/work/project", "sessionId": fixture.SESSION_ONE_ID,
    "version": "2.1.330",
})
FIRST_REPLY_EVENT = replace(
    raw_event(json.loads(FIRST_REPLY), harness=CLAUDE_CODE_HARNESS, source_type="transcript", raw_event_id="t1"),
    source_position="1",
)
# The same reply as the final reply of its turn.
FINAL_REPLY_EVENT = replace(FIRST_REPLY_EVENT, payload=FIRST_REPLY.replace('"tool_use"', '"end_turn"').encode())


def test_a_notification_hook_opens_the_lead_turn() -> None:
    """Open the lead turn from the hook, and keep the first reply in that turn."""
    translator = ClaudeCanonicalTranslator()
    hook = _hook(NOTIFICATION)

    opened = translator.translate(hook)
    replied = translator.translate(FIRST_REPLY_EVENT)

    turn = prompt_turn_id(hook, ClaudeCodePromptId(PROMPT_ID))
    assert [started.turn_id for started in payloads(opened, event_conversation.TurnStarted)] == [turn]
    assert not payloads(replied, event_conversation.TurnStarted)
    assert {fact.turn_id for fact in replied.canonical_events} == {turn}


def test_a_late_final_reply_keeps_its_turn() -> None:
    """Keep the final reply in its own turn when the next notification opened a turn first.

    The hooks come at once, and the transcript comes later. In the e2e, the
    Stop hook of a turn and the prompt hook of the next notification came
    before the final reply of the turn (2026-11-23: a monitor and a subagent
    scenario). The reply then went to the new turn.
    """
    translator = ClaudeCanonicalTranslator()
    first_hook = _hook(NOTIFICATION)
    translator.translate(first_hook)
    translator.translate(_hook(None, hook_event_name="Stop", stop_hook_active=False))
    translator.translate(_hook(NOTIFICATION, prompt_id="a0168825-5d9c-435b-8da3-2ec210764e97"))

    replied = translator.translate(FINAL_REPLY_EVENT)

    first_turn = prompt_turn_id(first_hook, ClaudeCodePromptId(PROMPT_ID))
    messages = payloads(replied, event_conversation.MessageCreated)
    assert [message.turn_id for message in messages] == [first_turn]
    assert [finished.turn_id for finished in payloads(replied, event_conversation.TurnFinished)] == [first_turn]


def test_a_peer_message_hook_opens_the_lead_turn() -> None:
    """Open the lead turn from the hook of a message that a subagent sends to its lead."""
    hook = _hook(PEER_MESSAGE)

    opened = ClaudeCanonicalTranslator().translate(hook)

    turn = prompt_turn_id(hook, ClaudeCodePromptId(PROMPT_ID))
    assert [started.turn_id for started in payloads(opened, event_conversation.TurnStarted)] == [turn]


def test_a_person_prompt_hook_opens_no_turn() -> None:
    """Open no turn from the hook of a person prompt.

    The transcript record of the prompt opens its turn and names the prompt
    message.
    """
    hook = _hook("push and update the MR description")

    assert not payloads(ClaudeCanonicalTranslator().translate(hook), event_conversation.TurnStarted)


def test_a_subagent_hook_opens_no_turn() -> None:
    """Open no turn from the notification hook of a subagent."""
    lead = session_domain.ids.ActorId(fixture.SESSION_ONE_LEAD_ID)
    subagent = session_domain.ids.ActorId("afd395e776edb3999")
    hook = replace(_hook(NOTIFICATION), actor_id=subagent, parent_actor_id=lead)

    assert not payloads(ClaudeCanonicalTranslator().translate(hook), event_conversation.TurnStarted)


def test_the_lead_works_after_its_last_subagent() -> None:
    """Keep the lead at work when its turn opens before the result of its last subagent."""
    assignment_id = session_values.FIRST_ASSIGNMENT_ID

    state = folding.fold(
        *session_fixtures.alive(),
        session_domain.event_actor.ActorAssignmentStarted(
            assignment_id, session_domain.content.TextContent(session_values.ASSIGNMENT_PROMPT),
        ),
        session_fixtures.succeeded_turn(),
        folding.committed(
            session_domain.event_actor.ActorStarted(
                session_values.CHILD_ACTOR_NAME, session_domain.messaging.ActorRole.CHILD,
            ),
            actor_id=session_values.CHILD,
            parent_actor_id=session_values.LEAD,
            cursor=session_values.ASSIGNMENT_START_CURSOR,
        ),
        folding.committed(event_conversation.TurnStarted(None), cursor=session_values.ASSIGNMENT_START_CURSOR + 1),
        folding.committed(
            session_domain.event_actor.ActorAssignmentFinished(
                assignment_id,
                session_domain.outcomes.Outcome.SUCCEEDED,
                session_domain.content.TextContent("All 15 modules are changed or checked."),
                None,
            ),
            actor_id=session_values.CHILD,
            parent_actor_id=session_values.LEAD,
            cursor=session_values.ASSIGNMENT_RESULT_CURSOR,
        ),
    )

    lead = actor_access.lead_actor(state)
    assert lead is not None
    assert lead.status == "working"
    assert lead.running_assignment_ids_internal == ()


def _hook(prompt: str | None, **changes: object) -> RawEvent:
    document = json.loads(NOTIFICATION_HOOK) | {"prompt": prompt} | changes
    return raw_event(document, harness=CLAUDE_CODE_HARNESS, source_type=fixture.HOOK_SOURCE, raw_event_id="hook-0")

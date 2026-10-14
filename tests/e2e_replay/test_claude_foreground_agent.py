# Copyright (c) 2026 Zhambyl Yermagambet
"""Replay a Claude Code Agent call that runs in the foreground."""

from typing import TYPE_CHECKING

from domain.content import Content
from domain.event_actor import ActorAssignmentFinished
from domain.ids import SessionId
from domain.outcomes import Outcome
from harness.impl.claude_code.canonical.support import content
from harness.models.raw_events import RawEvent
from tests.e2e_replay import claude_turn_support as support
from tests.provider_graph import ProviderGraph

if TYPE_CHECKING:
    from tests.plugin_tests.support_values import JsonValue

FOREGROUND_AGENT = "audit_claude_foreground_agent.jsonl"
AGENT_RESULT = "ok"


# Harness limit: claude_code only. Only Claude Code has a foreground Agent call.
def test_foreground_agent_finishes_assignment() -> None:
    """Finish a foreground assignment with its result when its call returns.

    Only a background agent sends a task notification at its end. A foreground
    Agent call returns with the result of the agent.
    """
    application = ProviderGraph()
    prompt, call, result, answer = support.transcript(FOREGROUND_AGENT)
    support.process(application, support.session_start(FOREGROUND_AGENT), prompt, call, result)
    support.process(application, _returned(), answer)
    assert _finished_assignments(application) == [("succeeded", content(AGENT_RESULT, markdown=True))]
    assert not _running_assignments(application)


def _finished_assignments(application: ProviderGraph) -> list[tuple[Outcome, Content | None]]:
    payloads = (event.payload for event in support.events(application))
    return [(payload.outcome, payload.result) for payload in payloads if isinstance(payload, ActorAssignmentFinished)]


def _running_assignments(application: ProviderGraph) -> list[str]:
    state = application.session_data.read(SessionId(support.SESSION_ID))
    assert state is not None
    return [assignment for actor in state.actors for assignment in actor.running_assignment_ids_internal]


def _returned() -> RawEvent:
    blocks: JsonValue = [{"type": "text", "text": AGENT_RESULT}]
    response: JsonValue = {"status": "completed", "agentId": "agent-probe", "content": blocks}
    return support.hook(
        {
            "hook_event_name": "PostToolUse",
            "prompt_id": support.PROMPT_ONE,
            "tool_use_id": "toolu_agent",
            "tool_name": "Agent",
            "tool_input": {"description": "probe", "run_in_background": False},
            "tool_response": response,
        },
        "agent-returned",
    )

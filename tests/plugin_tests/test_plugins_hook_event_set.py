# Copyright (c) 2026 Zhambyl Yermagambet
"""Record only the Claude Code hook events that give a fact or a reply."""

import json
from dataclasses import replace

import pytest

from domain import event_actor, event_session, ids as domain_ids
from harness.impl.claude_code.canonical.translator import ClaudeCanonicalTranslator
from harness.impl.claude_code.hooks import constants, gateway as claude_hooks
from tests.harness_names import CLAUDE_CODE_HARNESS
from tests.plugin_tests import vocabulary as fixture
from tests.plugin_tests.support_events import raw_event
from tests.plugin_tests.support_hooks import hook_request

# The hook events that an install from before the hook set still sends. Each
# delivery started a hook process and wrote a raw event and a verdict.
UNREAD_EVENTS = (
    "PostToolBatch",
    "MessageDisplay",
    "Notification",
    "TeammateIdle",
    "CwdChanged",
    "ConfigChange",
    "InstructionsLoaded",
    "FileChanged",
    "Elicitation",
    "ElicitationResult",
    "PermissionDenied",
    "PostCompact",
    "Setup",
    "UserPromptExpansion",
)
SESSION_START_PAYLOADS = (event_session.SessionStarted, event_actor.ActorStarted)


def _payload(hook_name: str, **fields: str) -> bytes:
    return json.dumps({
        fixture.HOOK_EVENT_NAME_FIELD: hook_name,
        fixture.SESSION_ID_FIELD: fixture.CLAUDE_SESSION_ID,
        fixture.TRANSCRIPT_PATH: fixture.WORK_CLAUDE_JSONL_PATH,
        fixture.CWD_FIELD: fixture.WORK_PATH,
        **fields,
    }).encode()


def test_unread_events_write_no_raw_event() -> None:
    """An unread event costs no row, and a field that baqylau does not know causes no error."""
    gateway = claude_hooks.ClaudeHookGateway()

    responses = [
        gateway.receive_hook(hook_request(_payload(hook_name, field_from_a_new_version="x")))
        for hook_name in UNREAD_EVENTS
    ]

    assert sum(len(response.raw_events) for response in responses) == 0
    assert {response.reply for response in responses} == {b""}


@pytest.mark.parametrize("hook_name", sorted(constants.HookEvent))
def test_each_read_event_writes_its_raw_event(hook_name: str) -> None:
    """Verify that the gateway keeps each event that baqylau reads."""
    response = claude_hooks.ClaudeHookGateway().receive_hook(
        hook_request(_payload(hook_name, agent_id="agent-one")),
    )

    assert response.raw_events
    assert response.raw_events[0].source_name == hook_name


def test_unread_events_are_not_read_events() -> None:
    """Verify that the list in this test and the hook set do not overlap."""
    assert set(constants.HookEvent).isdisjoint(UNREAD_EVENTS)


@pytest.mark.parametrize("hook_name", UNREAD_EVENTS)
def test_unread_event_gives_no_new_fact(hook_name: str) -> None:
    """The translator gives no fact for an unread event that a read event does not give.

    A lead delivery gives only the session start, which each read event of the
    lead also gives. A subagent delivery gives nothing. If a translator rule
    for one of these events comes, this test fails, and the event must go into
    `HookEvent`.
    """
    lead = raw_event(
        json.loads(_payload(hook_name)),
        harness=CLAUDE_CODE_HARNESS,
        source_type=fixture.HOOK_SOURCE,
        raw_event_id=f"lead-{hook_name}",
    )
    subagent = replace(
        lead,
        raw_event_id=domain_ids.RawEventId(f"subagent-{hook_name}"),
        actor_id=domain_ids.ActorId(f"{fixture.SESSION_ONE_ID}:agent-one"),
        parent_actor_id=lead.actor_id,
    )
    translator = ClaudeCanonicalTranslator()

    lead_facts = translator.translate(lead).canonical_events
    subagent_facts = translator.translate(subagent).canonical_events

    assert all(isinstance(fact.payload, SESSION_START_PAYLOADS) for fact in lead_facts)
    assert not subagent_facts

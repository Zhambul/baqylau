# Copyright (c) 2026 Zhambyl Yermagambet
"""Replay a Codex child turn whose end record is lost."""

import json
from dataclasses import replace
from pathlib import Path

from domain.entry_base import RunState, TurnState
from domain.entry_conversation import TurnFinishedBody
from domain.entry_shells import ShellFinishedBody
from domain.ids import ActorId, SessionId
from engine.interpret.loop import Interpreter
from tests.harness_names import CODEX_HARNESS
from tests.plugin_tests import vocabulary as fixture
from tests.plugin_tests.support_events import raw_event
from tests.provider_graph import ProviderGraph

SESSION = SessionId("session-one")
FIXTURE = Path(__file__).parents[1] / "e2e" / "fixtures" / "audit_codex_child_lost_turn_end.jsonl"


# Harness limit: codex only. Only Codex starts a new turn in a file whose last turn has no end record.
def test_new_turn_ends_lost_turn() -> None:
    """End a child turn, its command and its assignment when the next turn starts.

    Codex stopped in the middle of the first turn, so that turn has no end
    record. Codex runs one turn at a time, so the next start ends it.
    """
    application = _child_replay()

    entries = application.session_data.entries_page(SESSION, limit=100).entries
    assert [entry.body.state for entry in entries if isinstance(entry.body, TurnFinishedBody)] == [
        TurnState.ABORTED,
        TurnState.FINISHED,
    ]
    assert [entry.body.state for entry in entries if isinstance(entry.body, ShellFinishedBody)] == [
        RunState.CANCELLED,
    ]
    state = application.session_data.read(SESSION)
    assert state is not None
    assert all(not actor.running_assignment_ids_internal for actor in state.actors)


def _child_replay() -> ProviderGraph:
    """Replay the first line as the start of the lead, and the other lines as a child rollout.

    Returns:
        The separate application used by the test.

    """
    application = ProviderGraph()
    lines = FIXTURE.read_text().splitlines()
    lead_start = raw_event(
        json.loads(lines[0]), harness=CODEX_HARNESS, source_type="rollout", raw_event_id="lead", source_position="0",
    )
    application.raw_events.record((lead_start,))
    application.raw_events.record(tuple(
        replace(
            raw_event(
                json.loads(line),
                harness=CODEX_HARNESS,
                source_type="child_rollout",
                raw_event_id=f"child-record-{index}",
                source_position=str(index),
            ),
            source_name="child-fixture.jsonl",
            actor_id=ActorId("child-one"),
            parent_actor_id=ActorId(fixture.SESSION_ONE_LEAD_ID),
        )
        for index, line in enumerate(lines[1:], start=1)
    ))
    application.provider("interpreter", Interpreter).tick()
    application.reaction_loop.tick()
    return application

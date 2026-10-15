# Copyright (c) 2026 Zhambyl Yermagambet
"""Show the effort that OpenCode2 gives for the model of a step."""

from __future__ import annotations

import json
from typing import TYPE_CHECKING

import pytest

from domain.ids import ActorId, SessionId
from tests.e2e_replay import opencode2_replay_support as replay_support

if TYPE_CHECKING:
    from pathlib import Path

    from domain.actor_state import ActorFacts

SESSION_ID = "ses_effortAfterSwitch"
EVENT = "event"
DETAILS = "data"
IDENTITY = "id"
FIRST_MODEL = "deepseek-v4.1-flash"
FIRST_EFFORT = "max"
SECOND_TURN = "b"
# The keys that name a message of a turn.
MESSAGE_KEYS = frozenset(("inboxID", "assistantMessageID"))


# Harness limit: opencode2 only. Only OpenCode2 gives the effort as the variant of the model of a step.
@pytest.mark.parametrize(("model_id", "variant"), [
    pytest.param("kimi-k2.6", None, id="model-with-no-effort-values"),
    pytest.param(FIRST_MODEL, "low", id="model-with-an-effort"),
])
def test_effort_of_the_next_model(tmp_path: Path, model_id: str, variant: str | None) -> None:
    """Show the effort of the model of the last step, also when that model has no effort values."""
    lines = _two_turns(replay_support.fixture_lines("audit_opencode2_greeting.jsonl", SESSION_ID), model_id, variant)

    lead = _lead(replay_support.replay(tmp_path, SESSION_ID, lines))

    assert lead.model is not None
    assert model_id in lead.model.name
    assert lead.effort == variant


def _lead(replayed: replay_support.Replay) -> ActorFacts:
    state = replayed.application.session_data.read(SessionId(SESSION_ID))
    assert state is not None
    lead_id = ActorId(f"{SESSION_ID}:lead")
    return next(actor for actor in state.actors if actor.actor_id == lead_id)


def _two_turns(lines: list[str], model_id: str, variant: str | None) -> list[str]:
    """Run the greeting with the first model and its effort, then again with a second model.

    Returns:
        The records of the two turns.

    """
    first = [_with_model(line, FIRST_MODEL, FIRST_EFFORT) for line in lines]
    second = [_with_model(_next_turn(line), model_id, variant) for line in lines]
    return [*first, *second]


def _with_model(line: str, model_id: str, variant: str | None) -> str:
    record = json.loads(line)
    event = record[EVENT]
    if event["type"] == "session.step.started":
        model = {IDENTITY: model_id, "providerID": "opencode-go"}
        if variant is not None:
            model["variant"] = variant
        event[DETAILS]["model"] = model
    return json.dumps(record)


def _next_turn(line: str) -> str:
    record = json.loads(line)
    event = record[EVENT]
    event[IDENTITY] = f"{event[IDENTITY]}{SECOND_TURN}"
    record["turn_id"] = "evt_secondTurn"
    details = event[DETAILS]
    for key in details.keys() & MESSAGE_KEYS:
        details[key] = f"{details[key]}{SECOND_TURN}"
    return json.dumps(record)

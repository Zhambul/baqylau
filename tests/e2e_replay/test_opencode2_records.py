# Copyright (c) 2026 Zhambyl Yermagambet
"""Read OpenCode2 records that end a step early, that the reader refuses, or that move the session."""

from __future__ import annotations

import json
from typing import TYPE_CHECKING

from domain.ids import ActorId, SessionId
from tests.e2e_replay import opencode2_replay_support as replay_support

if TYPE_CHECKING:
    from pathlib import Path

    from domain.actor_state import ActorFacts

GREETING = "audit_opencode2_greeting.jsonl"
REPLY = '"text":"Hi"'
STEP_INPUT_TOKENS = 6495
STEP_COST = "0.0009758340000000001"
MOVED_DIRECTORY = "/projects/opencode/.claude/worktrees/feature"
EVENT = "event"
TYPE = "type"
DETAILS = "data"
IDENTITY = "id"
SESSION = "session"
LOCATION = "location"


# Harness limit: opencode2 only. Only OpenCode2 ends an interrupted model step with `session.step.failed`.
def test_interrupted_step_keeps_reply_and_usage(tmp_path: Path) -> None:
    """Keep the text, the tokens and the cost of a step that an interrupt ended.

    OpenCode2 ends an interrupted step with `session.step.failed`. Its text
    already ended, and the record has the usage of the step.
    """
    session_id = "ses_interruptedStep"
    lines = _interrupted(replay_support.fixture_lines(GREETING, session_id))
    replayed = replay_support.replay(tmp_path, session_id, lines)

    usage = _lead(replayed, session_id).usage
    assert REPLY in replayed.entries
    assert usage.tokens.input_tokens == STEP_INPUT_TOKENS
    assert str(usage.cost_in_usd) == STEP_COST


# Harness limit: opencode2 only. The OpenCode2 reader places each native record before translation.
def test_refused_record_keeps_the_log_going(tmp_path: Path) -> None:
    """Read the records after a record that the translator refuses.

    A known tool with an input of another shape is refused, so that the change
    stays visible. The refusal must be a verdict for that one record, and the
    reader must go on to the reply and its usage.
    """
    session_id = "ses_refusedRecord"
    lines = replay_support.fixture_lines(GREETING, session_id)
    lines.insert(4, _changed_shell_call(lines[3], session_id))
    replayed = replay_support.replay(tmp_path, session_id, lines)

    assert REPLY in replayed.entries
    assert _lead(replayed, session_id).usage.tokens.input_tokens == STEP_INPUT_TOKENS


# Harness limit: opencode2 only. Only an OpenCode2 session moves to another location.
def test_moved_session_shows_its_new_directory(tmp_path: Path) -> None:
    """Show the directory that a session moved to."""
    session_id = "ses_movedSession"
    lines = replay_support.fixture_lines(GREETING, session_id)
    lines.extend(_moved(lines, session_id))
    replayed = replay_support.replay(tmp_path, session_id, lines)

    state = replayed.application.session_data.read(SessionId(session_id))
    assert state is not None
    assert state.session is not None
    assert state.session.working_directory == MOVED_DIRECTORY


def _lead(replayed: replay_support.Replay, session_id: str) -> ActorFacts:
    state = replayed.application.session_data.read(SessionId(session_id))
    assert state is not None
    lead_id = ActorId(f"{session_id}:lead")
    return next(actor for actor in state.actors if actor.actor_id == lead_id)


def _interrupted(lines: list[str]) -> list[str]:
    """End the greeting step as OpenCode2 ends an interrupted step.

    Returns:
        The changed records. The cumulative usage record is not in them.

    """
    changed = []
    for line in lines:
        record = json.loads(line)
        event = record[EVENT]
        event_type = event[TYPE]
        if event_type == "session.step.ended":
            event[TYPE] = "session.step.failed"
            event[DETAILS].pop("finish")
            event[DETAILS]["error"] = {TYPE: "aborted", "message": "Step interrupted"}
        if event_type == "session.execution.succeeded":
            event[TYPE] = "session.execution.interrupted"
            record["message"] = None
        if event_type != "session.usage.updated":
            changed.append(json.dumps(record))
    return changed


def _changed_shell_call(template: str, session_id: str) -> str:
    record = json.loads(template)
    record[EVENT] = {
        IDENTITY: "evt_changedShellCall",
        TYPE: "session.tool.called",
        DETAILS: {"sessionID": session_id, IDENTITY: "call_changed", "input": {"command": ["ls"]}},
    }
    record["tool"] = {"name": "shell", "input": {"command": ["ls"]}}
    return json.dumps(record)


def _moved(lines: list[str], session_id: str) -> list[str]:
    """Move the session, and write a second turn at its new location.

    Returns:
        The move record and the records of the second turn.

    """
    records = [json.loads(line) for line in (lines[0], *lines)]
    records[0][EVENT] = {
        IDENTITY: "evt_movedSession",
        TYPE: "session.moved",
        DETAILS: {"sessionID": session_id, LOCATION: {"directory": MOVED_DIRECTORY}},
    }
    for record in records:
        event = record[EVENT]
        event[IDENTITY] = "".join((event[IDENTITY], "m"))
        record[SESSION][LOCATION] = {"directory": MOVED_DIRECTORY}
    return list(map(json.dumps, records))

# Copyright (c) 2026 Zhambyl Yermagambet
"""Give a finished fixture session more live input: a late record, or a resumed turn."""

from __future__ import annotations

from typing import TYPE_CHECKING

from repository.impl.sqlite import raw_events
from tests.harness_names import CLAUDE_CODE_HARNESS
from tests.plugin_tests.support_events import raw_event

if TYPE_CHECKING:
    from harness.models.raw_events import RawEvent
    from tests.extension_host.history_reprocessing_fixture import HistoryCase
    from tests.plugin_tests.support_values import JsonValue

LATE_INPUT = "late"
PROMPT_TWO = "prompt-two"
REPLY_TWO = "reply-two"
TRANSCRIPT = "transcript"
TYPE = "type"
WORK_DIRECTORY = "/work"
MODEL = "claude-opus-5-5"


def interpret_live(case: HistoryCase, raw: RawEvent) -> None:
    """Record one more input of the session, interpret it in the live history, and fold it."""
    raw_events.SqliteRawEventRepository(case.database).record((raw,))
    batch = case.pipeline.pipeline.batch()
    assert batch.interpret_pending(case.pipeline.core.phase, bool) == 1
    case.loop.drain(bool)


def late_reply() -> RawEvent:
    """Build a late assistant reply of the finished session.

    Returns:
        A record with facts.

    """
    return _transcript(LATE_INPUT, "1", _reply("late-one", "prompt-one", "a late reply"))


def unknown_record() -> RawEvent:
    """Build a late record that the translator does not know: it gets a verdict and no fact.

    Returns:
        A record without facts.

    """
    return _transcript(LATE_INPUT, "1", {TYPE: "a-record-of-a-new-version", "uuid": "late-one", "cwd": WORK_DIRECTORY})


def resumed_prompt() -> RawEvent:
    """Build the prompt of a resumed session, which opens a new turn.

    Returns:
        The prompt record.

    """
    return _transcript(PROMPT_TWO, "1", {
        TYPE: "user", "uuid": PROMPT_TWO, "parentUuid": "prompt-one", "cwd": WORK_DIRECTORY,
        "message": {"role": "user", "content": "go on after the resume"},
    })


def resumed_reply() -> RawEvent:
    """Build the reply in the turn of the resumed session.

    Returns:
        The reply record.

    """
    return _transcript(REPLY_TWO, "2", _reply(REPLY_TWO, PROMPT_TWO, "the answer after the resume"))


def _reply(uuid: str, parent: str, text: str) -> JsonValue:
    message: JsonValue = {
        "id": f"{uuid}-message", "role": "assistant", "model": MODEL, "stop_reason": "end_turn",
        "content": [{TYPE: "text", "text": text}],
    }
    return {TYPE: "assistant", "uuid": uuid, "parentUuid": parent, "cwd": WORK_DIRECTORY, "message": message}


def _transcript(raw_event_id: str, position: str, record: JsonValue) -> RawEvent:
    return raw_event(
        record, harness=CLAUDE_CODE_HARNESS, source_type=TRANSCRIPT, raw_event_id=raw_event_id,
        source_position=position,
    )

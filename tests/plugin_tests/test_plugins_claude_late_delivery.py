# Copyright (c) 2026 Zhambyl Yermagambet
"""Check a queued prompt that the transcript gives after the Stop hook of its turn."""

from __future__ import annotations

from typing import TYPE_CHECKING

from harness.impl.claude_code.canonical.translator import ClaudeCanonicalTranslator
from tests.harness_names import CLAUDE_CODE_HARNESS
from tests.plugin_tests import vocabulary as fixture
from tests.plugin_tests.collaboration_queued_support import assert_queued_attachment_turns
from tests.plugin_tests.support_events import raw_event

if TYPE_CHECKING:
    from harness.models.raw_events import TranslationResult
    from tests.plugin_tests.support_values import JsonValue


def test_a_delivery_after_the_stop_joins_its_turn() -> None:
    """Keep a queued prompt in the turn that Claude Code gave it to.

    Claude Code gives a prompt that comes during work to the running turn. When
    the answer comes at once, the pushed Stop hook can come before the next read
    of the transcript, which has the delivery and the answer. No other Stop
    follows, so a new turn of the delivery would never end.
    """
    translator = ClaudeCanonicalTranslator()
    first = _transcript(translator, {
        fixture.TYPE_FIELD: fixture.USER,
        fixture.UUID_FIELD: fixture.FIRST_PROMPT_ID,
        fixture.MESSAGE_FIELD: {fixture.ROLE_FIELD: fixture.USER, fixture.CONTENT_FIELD: "Run a command"},
    })
    stopped = translator.translate(
        raw_event(
            {fixture.HOOK_EVENT_NAME_FIELD: fixture.STOP_HOOK, fixture.HOOK_EVENT_ID_FIELD: fixture.QUEUED_STOP_ID},
            harness=CLAUDE_CODE_HARNESS,
            source_type=fixture.HOOK_SOURCE,
            raw_event_id=fixture.QUEUED_STOP_ID,
        ),
    )
    queued = _transcript(translator, {
        fixture.TYPE_FIELD: fixture.ATTACHMENT,
        fixture.UUID_FIELD: fixture.QUEUED_PROMPT_ID,
        fixture.ATTACHMENT: {
            fixture.TYPE_FIELD: "queued_command",
            fixture.PROMPT_KIND: "Reply after the command",
            "commandMode": fixture.PROMPT_KIND,
        },
    })
    answer = _transcript(translator, {
        fixture.TYPE_FIELD: fixture.ASSISTANT,
        fixture.UUID_FIELD: fixture.QUEUED_ANSWER,
        fixture.MESSAGE_FIELD: {
            fixture.ID_FIELD: "queued-response",
            fixture.CONTENT_FIELD: [{fixture.TYPE_FIELD: fixture.TEXT_FIELD, fixture.TEXT_FIELD: "done"}],
            fixture.STOP_REASON_FIELD: fixture.END_TURN_ID,
        },
    })

    assert_queued_attachment_turns(first, queued, stopped, answer)


def _transcript(translator: ClaudeCanonicalTranslator, record: dict[str, JsonValue]) -> TranslationResult:
    return translator.translate(
        raw_event(
            record,
            harness=CLAUDE_CODE_HARNESS,
            source_type=fixture.TRANSCRIPT_SOURCE,
            raw_event_id=str(record[fixture.UUID_FIELD]),
        ),
    )

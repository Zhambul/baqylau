# Copyright (c) 2026 Zhambyl Yermagambet
"""Read the records that Claude Code writes at a usage limit.

Claude Code 2.1.296 added `usageLimitNote` to the meta note that asks the model
to wrap up, and `apiError` and `apiErrorParams` to the synthetic reply that
tells the limit. Both models forbid an unknown field, and the feed lost the
limit message.
"""

import json
from pathlib import Path

from domain.event_conversation import MessageCreated
from harness.impl.claude_code.canonical import transcript
from harness.impl.claude_code.canonical.translator import ClaudeCanonicalTranslator
from tests.harness_names import CLAUDE_CODE_HARNESS
from tests.plugin_tests.support_events import payloads, raw_event
from tests.plugin_tests.support_values import text_of

# The wrap-up note and the limit reply of session 0c0d27b6, with the ids cut down.
RECORDS = Path(__file__).parent / "e2e" / "fixtures" / "claude_usage_limit.jsonl"
WRAP_UP_NOTE, LIMIT_REPLY = RECORDS.read_text(encoding="utf-8").splitlines()
LIMIT_TEXT = "You've hit your session limit · resets 1:40pm (Asia/Makassar)"


def test_wrap_up_note_is_meta() -> None:
    """Read the wrap-up note as a note from Claude Code, not as a prompt of the person."""
    note = transcript.parse_line(WRAP_UP_NOTE)

    assert isinstance(note, transcript.PromptTranscriptRecord)
    assert note.meta


def test_limit_reply_is_a_failed_answer() -> None:
    """Show the limit text, and end the turn as failed as for each API error."""
    reply = transcript.parse_line(LIMIT_REPLY)
    translation = ClaudeCanonicalTranslator().translate(
        raw_event(json.loads(LIMIT_REPLY), harness=CLAUDE_CODE_HARNESS, source_type="transcript", raw_event_id="limit"),
    )
    shown = [fact.payload.content for fact in payloads(translation, MessageCreated)]

    assert isinstance(reply, transcript.AssistantTranscriptRecord)
    assert reply.api_error
    assert list(map(text_of, shown)) == [LIMIT_TEXT]

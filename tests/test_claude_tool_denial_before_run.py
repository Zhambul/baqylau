# Copyright (c) 2026 Zhambyl Yermagambet
"""Check the Claude Code 2.1.326 refused tool result that the strict model refused.

Claude Code 2.1.326 adds `toolDenialBeforeRun: true` to the tool result of a
tool call that the person refused before it ran. The strict model refused the
key, so each refused question and each refused plan was a failed translation
(e2e, 2026-11-17: 3 records), and the close control failed when it read such a
record. `toolDenialKind: "user-rejected"` already marks the refusal, so
nothing reads the new key.
"""

import json
from dataclasses import replace

from domain.event_work import QuestionAnswered, QuestionAsked
from harness.impl.claude_code.canonical.record_transcript_entries import UserRecord
from harness.impl.claude_code.canonical.translator import ClaudeCanonicalTranslator
from harness.models.raw_events import RawEvent
from tests.harness_names import CLAUDE_CODE_HARNESS
from tests.plugin_tests.support_events import payloads, raw_event

QUESTION_ID = "toolu_01XWGbTBQHnWhSmJ7wdkiKcs"
# The keys of a live Claude Code 2.1.326 question call record, with a short usage.
QUESTION = """
{"parentUuid": "3f0b7538-fd62-4945-96e5-553a3c7f5b98", "isSidechain": false,
 "message": {"model": "claude-haiku-5-5", "id": "msg_011Ch83DLmoCCkkNsPFBjEme", "type": "message",
  "role": "assistant", "content": [{"type": "tool_use", "id": "toolu_01XWGbTBQHnWhSmJ7wdkiKcs",
   "name": "AskUserQuestion", "input": {"questions": [{"question": "Which draft shade should I use?",
    "header": "Shade", "multiSelect": false, "options": [
     {"label": "Blue", "description": "Use blue"},
     {"label": "Green", "description": "Use green"}]}]},
   "caller": {"type": "direct"}}],
  "container": null, "stop_reason": "tool_use", "stop_sequence": null, "stop_details": null,
  "usage": {"input_tokens": 2, "output_tokens": 222}, "diagnostics": null, "context_management": null},
 "toolInputStreamMs": 292, "apiBlockIndex": 1, "requestId": "req_011Ch83DLQTviEhq25eexBE2",
 "requestRef": "fb15d2ad-6f8d-4f10-8ab7-9e4ca98478ef", "requestedModel": "claude-haiku-5-5",
 "promptCacheRequested": "1h", "type": "assistant", "uuid": "f8b7ee51-5e8b-4e85-907a-7c7055bbe828",
 "timestamp": "2026-11-17T06:37:32.290Z", "advisorModel": "claude-fable-5-2", "effort": "low",
 "perTurnEffort": "low", "madeBy": "model", "userType": "external", "entrypoint": "cli",
 "version": "2.1.326"}
"""
# The keys of the live result of the question call, which the person dismissed.
REFUSED_QUESTION = """
{"parentUuid": "f8b7ee51-5e8b-4e85-907a-7c7055bbe828", "isSidechain": false,
 "promptId": "3c2f2a26-dc9b-4639-9e55-a7e679b5197f", "type": "user",
 "message": {"role": "user", "content": [{"type": "tool_result",
  "content": "The user doesn't want to proceed with this tool use. The tool use was rejected.",
  "is_error": true, "tool_use_id": "toolu_01XWGbTBQHnWhSmJ7wdkiKcs"}]},
 "uuid": "4c0c4cc9-906f-45dd-84b3-134a8f576b07", "timestamp": "2026-11-17T06:37:32.600Z",
 "toolUseResult": "User rejected tool use", "toolDenialKind": "user-rejected", "toolDenialBeforeRun": true,
 "sourceToolAssistantUUID": "f8b7ee51-5e8b-4e85-907a-7c7055bbe828",
 "userType": "external", "entrypoint": "cli", "version": "2.1.326"}
"""


def test_the_refused_result_keeps_the_key() -> None:
    """Read the key of a Claude Code 2.1.326 tool result that the person refused before it ran."""
    record = UserRecord.model_validate_json(REFUSED_QUESTION)

    assert record.tool_denial_kind == "user-rejected"
    assert record.tool_denial_before_run is True


def test_a_dismissed_question_is_answered() -> None:
    """Ask the question of a Claude Code 2.1.326 reply, and answer it from the refused result."""
    translator = ClaudeCanonicalTranslator()
    asked = translator.translate(_transcript_event(QUESTION, 0))

    answered = translator.translate(_transcript_event(REFUSED_QUESTION, 1))

    assert [question.payload.attention_id for question in payloads(asked, QuestionAsked)] == [QUESTION_ID]
    answers = [answer.payload for answer in payloads(answered, QuestionAnswered)]
    assert [(answer.attention_id, answer.answers) for answer in answers] == [(QUESTION_ID, ())]


def _transcript_event(line: str, position: int) -> RawEvent:
    event_id = f"claude-{position}"
    return replace(
        raw_event(json.loads(line), harness=CLAUDE_CODE_HARNESS, source_type="transcript", raw_event_id=event_id),
        source_position=str(position),
    )

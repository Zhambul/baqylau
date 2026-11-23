# Copyright (c) 2026 Zhambyl Yermagambet
"""Check the Claude Code 2.1.325 records that the strict models refused.

Claude Code 2.1.325 adds `madeBy` to each assistant record, and
`holdsPersonsWords` to a tool result that holds the words of the person. The
strict models refused both keys, so each reply, each tool call and each
refused question was a failed translation (e2e, 2026-11-14: 294 records;
live: 69 records). A reply that came from the input or from an imported
session is not a model reply, so the model refuses it.

Claude Code 2.1.330 also writes `madeBy: "other"` on its synthetic "No response
requested." reply (live, 2026-11-23: 2 failed records, when Claude Code resumed
two sessions after an interrupt and a restart of the computer). The model
accepts "other" only on a synthetic reply, and that reply gives no fact.
"""

import json
from dataclasses import replace

import pytest
from pydantic import ValidationError

from domain.event_work import QuestionAnswered, QuestionAsked
from domain.records import RecordedTranslationDecision
from harness.impl.claude_code.canonical.record_transcript_entries import AssistantRecord
from harness.impl.claude_code.canonical.translator import ClaudeCanonicalTranslator
from harness.models.raw_events import RawEvent
from tests.harness_names import CLAUDE_CODE_HARNESS
from tests.plugin_tests.support_events import payloads, raw_event

QUESTION_ID = "toolu_01WTnesfAj6b4JfgiZ69p5LB"
# The keys of a live Claude Code 2.1.325 question call record, with a short usage.
QUESTION = """
{"parentUuid": "7d261488-f56c-46b9-8217-3c534c2651f9", "isSidechain": false,
 "message": {"model": "claude-haiku-5-5", "id": "msg_011Ch1ayEWKXEcMDLb5BBLDF", "type": "message",
  "role": "assistant", "content": [{"type": "tool_use", "id": "toolu_01WTnesfAj6b4JfgiZ69p5LB",
   "name": "AskUserQuestion", "input": {"questions": [{"question": "Which approach should I use?",
    "header": "Approach", "multiSelect": false, "options": [
     {"label": "Direct", "description": "Use the direct approach"},
     {"label": "Staged", "description": "Use the staged approach"}]}]},
   "caller": {"type": "direct"}}],
  "container": null, "stop_reason": "tool_use", "stop_sequence": null, "stop_details": null,
  "usage": {"input_tokens": 2, "output_tokens": 262}, "diagnostics": null, "context_management": null},
 "toolInputStreamMs": 285, "apiBlockIndex": 1, "requestId": "req_011Ch1ayEKR3YuVPdUoocHKy",
 "requestRef": "82e8a27e-c91e-4989-a1f1-aefd62f83797", "requestedModel": "claude-haiku-5-5",
 "promptCacheRequested": "1h", "type": "assistant", "uuid": "e9d76ec8-7d87-40b2-a6ff-ab5813c8199f",
 "timestamp": "2026-11-13T20:49:50.077Z", "advisorModel": "claude-fable-5-2", "effort": "low",
 "perTurnEffort": "low", "madeBy": "model", "userType": "external", "entrypoint": "cli",
 "version": "2.1.325"}
"""
# The keys of the live refused result of the question call, with short words of the person.
REFUSED_QUESTION = """
{"parentUuid": "e9d76ec8-7d87-40b2-a6ff-ab5813c8199f", "isSidechain": false,
 "promptId": "acbe9784-d046-4d74-b498-a0068cf7caf3", "type": "user",
 "message": {"role": "user", "content": [{"type": "tool_result",
  "content": "The tool use was rejected. To tell you how to proceed, the user said: Clarify the questions.",
  "is_error": true, "tool_use_id": "toolu_01WTnesfAj6b4JfgiZ69p5LB"}]},
 "uuid": "27ef26cc-8c37-4e93-9f60-8c0f65e02d75", "timestamp": "2026-11-13T20:49:51.114Z",
 "toolUseResult": "Error: The tool use was rejected. To tell you how to proceed, the user said: Clarify the questions.",
 "toolDenialKind": "user-rejected", "userFeedback": "Clarify the questions.", "holdsPersonsWords": true,
 "sourceToolAssistantUUID": "e9d76ec8-7d87-40b2-a6ff-ab5813c8199f",
 "permissionDecision": {"decision": "reject", "source": "user_reject", "reasonCode": "unknown"},
 "userType": "external", "entrypoint": "cli", "version": "2.1.325"}
"""

# The live synthetic reply of Claude Code 2.1.330 after a resume, with a short folder and usage.
NO_RESPONSE = """
{"parentUuid": "927558fc-09fd-4f69-867f-696078ad2124", "isSidechain": false, "type": "assistant",
 "uuid": "7f777e14-bae5-4fa4-9e0a-b3d0755b750a", "timestamp": "2026-11-23T03:12:26.364Z",
 "message": {"diagnostics": null, "id": "fe8cbbed-6932-4df4-a0de-ae394c3a6983", "container": null,
  "model": "<synthetic>", "role": "assistant", "stop_details": null, "stop_reason": "stop_sequence",
  "stop_sequence": "", "type": "message", "usage": {"input_tokens": 0, "output_tokens": 0},
  "content": [{"type": "text", "text": "No response requested."}], "context_management": null},
 "isApiErrorMessage": false, "madeBy": "other", "userType": "external", "entrypoint": "cli",
 "cwd": "/work/project", "sessionId": "ec3ffab7-fc20-4649-bb93-f704bec2313c", "version": "2.1.330",
 "gitBranch": "main", "slug": "atomic-napping-alpaca"}
"""


def test_a_refused_question_is_answered() -> None:
    """Ask the question of a Claude Code 2.1.325 reply, and answer it from the refused result."""
    translator = ClaudeCanonicalTranslator()
    asked = translator.translate(_transcript_event(QUESTION, 0))

    answered = translator.translate(_transcript_event(REFUSED_QUESTION, 1))

    assert [question.payload.attention_id for question in payloads(asked, QuestionAsked)] == [QUESTION_ID]
    assert [answer.payload.attention_id for answer in payloads(answered, QuestionAnswered)] == [QUESTION_ID]


@pytest.mark.parametrize("made_by", ["input", "other"])
def test_a_reply_not_from_the_model_is_refused(made_by: str) -> None:
    """Refuse a Claude Code 2.1.325 reply that came from the input or from an imported session."""
    record = json.loads(QUESTION) | {"madeBy": made_by}

    with pytest.raises(ValidationError, match="madeBy"):
        AssistantRecord.model_validate(record)


def test_the_no_response_reply_has_no_fact() -> None:
    """Give no fact for the synthetic "No response requested." reply of another maker."""
    translation = ClaudeCanonicalTranslator().translate(_transcript_event(NO_RESPONSE, 0))

    assert translation.canonical_events == ()
    assert translation.decision == RecordedTranslationDecision.IGNORED_NONSEMANTIC


def _transcript_event(line: str, position: int) -> RawEvent:
    event_id = f"claude-{position}"
    return replace(
        raw_event(json.loads(line), harness=CLAUDE_CODE_HARNESS, source_type="transcript", raw_event_id=event_id),
        source_position=str(position),
    )

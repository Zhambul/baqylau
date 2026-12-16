# Copyright (c) 2026 Zhambyl Yermagambet
"""Read the actual arguments of a question inside a JavaScript call."""

from __future__ import annotations

from typing import TYPE_CHECKING

from pydantic import BaseModel

from harness.impl.codex.canonical.item_function_calls import question_record
from harness.impl.codex.canonical.record_config import OPEN_FOREIGN
from harness.impl.codex.canonical.record_execution_arguments import AskArguments
from harness.impl.codex.canonical.record_tool_records import ExecResultRecord
from harness.impl.codex.canonical.translator_question_results import question_asked, question_result
from harness.impl.codex.ids_session_types import CodexCallId

if TYPE_CHECKING:
    from harness.impl.codex.canonical import translator_dependencies as dependencies


class QuestionHook(BaseModel):
    """Read the fields that Codex supplies before and after the dialog."""

    model_config = OPEN_FOREIGN
    hook_event_name: str
    tool_use_id: CodexCallId
    tool_input: AskArguments
    tool_response: str | None = None


def question_events(
    raw_event: dependencies.translator_service_dependencies.raw_events.RawEvent,
) -> list[
    dependencies.translator_type_dependencies.event_base.CanonicalEvent[
        dependencies.translator_type_dependencies.event_base.EventPayload
    ]
]:
    """Use the hook ID because the outer script can call several tools.

    Returns:
        The question or its answer.

    """
    hook = QuestionHook.model_validate_json(raw_event.payload)
    record = question_record(hook.tool_use_id, hook.tool_input)
    if record is None:
        return []
    if hook.hook_event_name == "PreToolUse":
        return [question_asked(raw_event, record, hook.tool_use_id, None)]
    if hook.hook_event_name == "PostToolUse":
        result = ExecResultRecord(call_id=hook.tool_use_id, output=hook.tool_response or "", exit=None)
        return question_result(raw_event, record, result, None)
    return []

# Copyright (c) 2026 Zhambyl Yermagambet
"""Show a dialog only when Grok confirms that it is visible."""

from dataclasses import dataclass

from domain import attention, event_work, ids
from domain.event_base import EventPayload
from harness.impl.grok import questions, records

PERMISSION = ids.QuestionId("grok:execute")
ALLOW = "Allow once"
REJECT = "Reject"


@dataclass
class Dialog:
    """Match the native notification with the request that caused it."""

    request: records.Activity | None = None
    permission: ids.AttentionId | None = None

    def observe(self, record: records.Activity) -> tuple[EventPayload, ...]:
        """Ignore tool calls that Grok rejects before it asks the user.

        Returns:
            The question or the permission outcome.

        """
        if record.hook_event_name == "PreToolUse" and not self.permission:
            self.request = record
        if record.hook_event_name == "Notification" and self.request:
            return self._notify(record.notification_type, self.request)
        if self.permission and self.request:
            return self._resolve(record, self.request)
        return ()

    def _resolve(self, record: records.Activity, request: records.Activity) -> tuple[EventPayload, ...]:
        if record.hook_event_name == "StopCancelled":
            return self._answer(REJECT if record.reason == "permission_rejected" else None)
        if record.tool_use_id == request.tool_use_id and record.hook_event_name.startswith("PostTool"):
            return self._answer(ALLOW)
        return ()

    def _notify(self, kind: str | None, request: records.Activity) -> tuple[EventPayload, ...]:
        if kind == "elicitation_dialog":
            return questions.payloads(request)
        if kind == "permission_prompt":
            return self._permission(request)
        return ()

    def _permission(self, request: records.Activity) -> tuple[EventPayload, ...]:
        if not request.tool_input or not request.tool_input.command or not request.tool_use_id:
            return ()
        self.permission = ids.AttentionId(f"permission:{request.tool_use_id}")
        choices = (attention.AttentionChoice(ALLOW), attention.AttentionChoice(REJECT))
        prompt = attention.AttentionPrompt(
            PERMISSION,
            "Allow Execute?",
            request.tool_input.command,
            multiple=False,
            choices=choices,
            free_text=False,
        )
        return (event_work.QuestionAsked(self.permission, (prompt,)),)

    def _answer(self, label: str | None) -> tuple[EventPayload, ...]:
        if self.permission is None:
            return ()
        answers = (attention.AttentionAnswer(PERMISSION, (label,)),) if label else ()
        resolved = event_work.QuestionAnswered(self.permission, answers, None)
        self.permission = None
        return (resolved,)

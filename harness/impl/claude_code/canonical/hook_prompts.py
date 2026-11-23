# Copyright (c) 2026 Zhambyl Yermagambet
"""Open the lead turn of a task notification or a peer message from its prompt hook."""

from __future__ import annotations

from typing import TYPE_CHECKING

from domain.event_conversation import TurnStarted
from harness.impl.claude_code.canonical.support import event, hook_delivery
from harness.models.raw_event_builders import CanonicalEventDraft

if TYPE_CHECKING:
    from domain.event_base import CanonicalEvent, EventPayload
    from harness.impl.claude_code.canonical import records
    from harness.impl.claude_code.canonical.turns import TurnSemantics
    from harness.models.raw_events import RawEvent

PROMPT_HOOK = "UserPromptSubmit"
TASK_NOTIFICATION_START = "<task-notification>"
PEER_MESSAGE_START = "<agent-message "


def prompt_hook_events(
    raw_event: RawEvent,
    hook: records.HookPayload,
    turn_semantics: TurnSemantics,
) -> list[CanonicalEvent[EventPayload]] | None:
    """Open the lead turn when Claude Code sends a task notification or a peer message to the model.

    Claude Code sends the notification of a finished subagent, background
    command or monitor, and the message of a subagent to its lead, to the
    model as a prompt. The prompt hook comes at once. The transcript gives the
    notification of a subagent to that subagent, and a peer message opens no
    turn there, so before, only the first reply of the lead opened its turn.
    Until that reply, the lead showed as waiting for the person, also when its
    last subagent was done and it thought (live, 2026-11-23: 18 s). A Stop hook
    that came before the first reply closed no turn, and the later turns of
    the lead closed one by one out of step. A notification that goes only into
    the transcript sends no request to the model and has no prompt hook.

    An ordinary prompt opens its turn from its transcript record, which names
    the prompt message, so its hook opens no turn.

    Returns:
        The turn start, no event, or None for another hook.

    """
    if hook.hook_event_name != PROMPT_HOOK:
        return None
    prompt = (hook.prompt or "").lstrip()
    if raw_event.parent_actor_id is not None or not prompt.startswith((TASK_NOTIFICATION_START, PEER_MESSAGE_START)):
        return []
    turn_id = turn_semantics.prompt_turn(raw_event, hook.prompt_id, hook_delivery(raw_event, hook))
    if not turn_semantics.begin(raw_event, turn_id):
        return []
    draft = CanonicalEventDraft("turn", str(turn_id), "started", TurnStarted(None), turn_id=turn_id)
    return [event(raw_event, draft)]

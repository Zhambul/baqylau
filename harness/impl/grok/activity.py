# Copyright (c) 2026 Zhambyl Yermagambet
"""Read Grok messages and tool results."""

from domain import event_actor, event_conversation as conversation, event_telemetry, ids, messaging
from domain.content import TextContent
from domain.event_base import EventPayload
from domain.outcomes import Outcome
from harness.impl.grok import operations, questions
from harness.impl.grok.records import Activity


def payloads(activity: Activity) -> tuple[EventPayload, ...]:
    """Read one turn event.

    Returns:
        The facts in delivery order.

    """
    event = activity.hook_event_name
    if event == "SessionEnd" and activity.subagent_type:
        return (event_actor.ActorFinished(activity.reason),)
    return _child(activity) if activity.subagent_type else _lead(activity)


def _lead(activity: Activity) -> tuple[EventPayload, ...]:
    event = activity.hook_event_name
    if event == "UserPromptSubmit":
        return _prompt(activity)
    if event == "StopCancelled":
        return (conversation.TurnAborted(activity.reason),)
    if event == "StopFailure":
        return (conversation.TurnFinished(None, Outcome.FAILED),)
    if event == "Stop":
        return _stop(activity)
    return _operation(activity)


def _child(activity: Activity) -> tuple[EventPayload, ...]:
    event = activity.hook_event_name
    key = ids.AssignmentId(str(activity.child or activity.session_id))
    if event == "SubagentStart":
        name = activity.description or activity.subagent_type or "Grok"
        return (event_actor.ActorStarted(name, messaging.ActorRole.CHILD),)
    if event == "UserPromptSubmit" and activity.prompt:
        prompt = TextContent(activity.prompt)
        return (event_actor.ActorAssignmentStarted(key, prompt, activity.description, prompt), *_prompt(activity))
    if event == "SubagentStop":
        result = TextContent(activity.last_assistant_message) if activity.last_assistant_message else None
        return (*_stop(activity), event_actor.ActorAssignmentFinished(key, Outcome.SUCCEEDED, result, None))
    if event in {"StopCancelled", "StopFailure"}:
        return (
            conversation.TurnAborted(activity.reason),
            event_actor.ActorAssignmentFinished(key, Outcome.CANCELLED, None, activity.reason),
        )
    return _operation(activity)


def _operation(activity: Activity) -> tuple[EventPayload, ...]:
    if activity.hook_event_name == "SessionStatus" and activity.used_tokens is not None and activity.window_tokens:
        return (event_telemetry.ContextReported(activity.used_tokens, activity.window_tokens, None),)
    if activity.hook_event_name == "PreCompact":
        return (event_telemetry.CompactionStarted(None),)
    if activity.hook_event_name == "PostCompact":
        return (event_telemetry.CompactionFinished(None, None),)
    if activity.tool_name == "ask_user_question":
        hidden = activity.hook_event_name == "PreToolUse" or activity.error == "Placeholder question not shown"
        return () if hidden else questions.payloads(activity)
    return operations.payloads(activity)


def _prompt(activity: Activity) -> tuple[EventPayload, ...]:
    if not activity.prompt or not activity.prompt.strip():
        return (conversation.TurnStarted(None),)
    prompt_id = ids.MessageId(activity.prompt_id or activity.timestamp.isoformat())
    return (
        conversation.TurnStarted(prompt_id),
        conversation.MessageCreated(
            prompt_id,
            messaging.MessageRole.USER,
            TextContent(activity.prompt),
            messaging.MessagePhase.PROMPT,
            None,
        ),
    )


def _stop(activity: Activity) -> tuple[EventPayload, ...]:
    if activity.reason == "shutdown":
        return ()
    text = activity.last_assistant_message
    if not text or not text.strip():
        return (conversation.TurnFinished(None, Outcome.SUCCEEDED),)
    identifier = activity.prompt_id or activity.timestamp.isoformat()
    reply = ids.MessageId(f"reply:{identifier}")
    return (
        conversation.MessageCreated(
            reply,
            messaging.MessageRole.ASSISTANT,
            TextContent(text),
            messaging.MessagePhase.END_TURN,
            None,
        ),
        conversation.TurnFinished(reply, Outcome.SUCCEEDED),
    )

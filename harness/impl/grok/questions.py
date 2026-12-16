# Copyright (c) 2026 Zhambyl Yermagambet
"""Read Grok question prompts and answers."""

from domain import attention, event_work, ids
from domain.event_base import EventPayload
from harness.impl.grok import records
from harness.impl.grok.question_records import Question


def payloads(activity: records.Activity) -> tuple[EventPayload, ...]:
    """Pair a question with the answer that Grok received.

    Returns:
        The question or its resolution.

    """
    if not activity.tool_use_id or not activity.tool_input:
        return ()
    key = ids.AttentionId(activity.tool_use_id)
    questions = activity.tool_input.questions
    if activity.hook_event_name == "PreToolUse":
        prompts = tuple(_prompt(question) for question in questions)
        return (event_work.QuestionAsked(key, prompts),) if prompts else ()
    response = activity.tool_response
    if isinstance(response, records.ToolResult) and response.success:
        answers = tuple(_answer(question, response.success) for question in questions)
        return (event_work.QuestionAnswered(key, answers, None),)
    return (event_work.QuestionAnswered(key, (), activity.error),)


def _prompt(question: Question) -> attention.AttentionPrompt:
    return attention.AttentionPrompt(
        ids.QuestionId(question.id),
        None,
        question.prompt,
        question.multiple,
        tuple(attention.AttentionChoice(option.label, option.description) for option in question.options),
    )


def _answer(question: Question, success: records.Success) -> attention.AttentionAnswer:
    labels: list[str] = []
    for selection in success.answers:
        if selection.question != question.id:
            continue
        chosen = (option.label for option in question.options if option.id in selection.selected)
        labels.extend(chosen)
        if selection.text:
            labels.append(selection.text)
    return attention.AttentionAnswer(ids.QuestionId(question.id), tuple(labels))

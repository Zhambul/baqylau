# Copyright (c) 2026 Zhambyl Yermagambet
"""Deliver one dashboard answer to a visible Grok dialog."""

from pydantic import TypeAdapter, ValidationError

from domain import attention, event_work, ids
from harness.impl.grok import composer
from harness.impl.grok.question_records import Answer
from harness.models import controls
from harness.services.terminal_driver import TerminalDriver

PROMPT_PREFIX = 32


def answer(
    request: controls.ControlRequest,
    control_context: controls.ControlContext,
) -> controls.ControlResult:
    """Select the requested options only in the matching question dialog.

    Returns:
        The delivery result.

    """
    pending = control_context.pending_attention
    window = control_context.terminal_window_id
    rejected = controls.ControlResult(
        request.request_id, controls.ControlAcknowledgement.REJECTED, "No matching question",
    )
    if not isinstance(request, controls.AnswerQuestion) or not isinstance(pending, event_work.QuestionAsked):
        return rejected
    if window is None or request.attention_id != pending.attention_id:
        return rejected
    driver = TerminalDriver(control_context.terminal)
    if not _deliver(request, driver, window, pending):
        return rejected
    return controls.ControlResult(request.request_id, controls.ControlAcknowledgement.ACKNOWLEDGED)


def _deliver(
    answer_question: controls.AnswerQuestion,
    terminal_driver: TerminalDriver,
    window_id: ids.WindowId,
    question_asked: event_work.QuestionAsked,
) -> bool:
    permission = question_asked.attention_id.startswith("permission:")
    if answer_question.decision == controls.AnswerDecision.DISCUSS and not permission:
        return _discuss(terminal_driver, window_id, question_asked.questions[0], answer_question.discussion)
    answers = _answers(answer_question)
    if len(answers) != len(question_asked.questions):
        return False
    if permission:
        return _permission(terminal_driver, window_id, question_asked.questions[0].prompt, answers[0])
    return all(
        _select(terminal_driver, window_id, prompt, choice)
        for prompt, choice in zip(question_asked.questions, answers, strict=True)
    )


def _answers(answer_question: controls.AnswerQuestion) -> tuple[Answer, ...]:
    if answer_question.answers is None:
        return ()
    try:
        return TypeAdapter(tuple[Answer, ...]).validate_json(answer_question.answers.json_text)
    except ValidationError:
        return ()


def _discuss(
    terminal_driver: TerminalDriver,
    window_id: ids.WindowId,
    attention_prompt: attention.AttentionPrompt,
    discussion: str | None,
) -> bool:
    if not _visible(terminal_driver, window_id, attention_prompt):
        return False
    if not terminal_driver.insert_text(window_id, "X", paste=False):
        return False
    return not discussion or (
        composer.wait(lambda: composer.empty(terminal_driver.read_text(window_id)))
        and terminal_driver.paste_text(window_id, discussion)
    )


def _select(
    terminal_driver: TerminalDriver,
    window_id: ids.WindowId,
    attention_prompt: attention.AttentionPrompt,
    answer: Answer,
) -> bool:
    labels = tuple(choice.label for choice in attention_prompt.choices)
    if not composer.wait(lambda: _visible(terminal_driver, window_id, attention_prompt)):
        return False
    if answer.other and not answer.selected:
        return terminal_driver.insert_text(window_id, "z", paste=False) and terminal_driver.paste_text(
            window_id, answer.other,
        )
    if not answer.selected or not set(answer.selected).issubset(labels):
        return False
    indices = (labels.index(label) + 1 for label in answer.selected)
    keys = tuple(map(str, indices))
    if attention_prompt.multiple:
        sent = terminal_driver.insert_text(window_id, "".join(keys), paste=False)
        return sent and terminal_driver.send_key(window_id, "enter")
    single = len(keys) == 1
    return single and terminal_driver.insert_text(window_id, keys[0], paste=False)


def _visible(
    terminal_driver: TerminalDriver, window_id: ids.WindowId, attention_prompt: attention.AttentionPrompt,
) -> bool:
    screen = terminal_driver.read_text(window_id) or ""
    return "Tab:next answer" in screen and attention_prompt.prompt[:PROMPT_PREFIX] in screen


def _permission(
    terminal_driver: TerminalDriver,
    window_id: ids.WindowId,
    command: str,
    answer: Answer,
) -> bool:
    screen = terminal_driver.read_text(window_id) or ""
    if "Allow Execute?" not in screen or "2/3:select" not in screen or "Yes, proceed" not in screen:
        return False
    lines = screen.rsplit("Allow Execute?", 1)[-1].splitlines()
    line = next(iter(lines[1:]), "").strip()
    visible = line.removeprefix("┃").strip().removeprefix("│").strip()
    if visible != command:
        return False
    if answer.selected == ("Allow once",):
        return terminal_driver.insert_text(window_id, "2", paste=False)
    return answer.selected == ("Reject",) and terminal_driver.insert_text(window_id, "3", paste=False)

# Copyright (c) 2026 Zhambyl Yermagambet
"""Find the end of the Claude Code question answers, and complete the review pane."""

from collections.abc import Callable

from harness.impl.claude_code.canonical.records import Question
from harness.impl.claude_code.controls import (
    ask_navigation,
    askdialog_screen as ask_screen,
    screen_driver as screen_actions,
)
from harness.impl.claude_code.controls.ask_models import AskContext, AskError
from harness.impl.claude_code.controls.askdialog_screen import SUBMIT_LABEL

STEP_TIMEOUT_SECONDS = 2.5
SUBMIT_TIMEOUT_SECONDS = 4.0


def answers_end(questions: list[Question], *, answered: bool) -> Callable[[str], bool]:
    """Build a check for the end of the answers: the review, or a closed dialog of one answered question.

    Claude Code closes a dialog with more than one question only from its
    review. While it draws the next question, a read can show the dialog
    without its footer, as if the dialog closed. In the live e2e under load
    (2026-11-23), the driver took such reads as the end after question 1 of 2.
    So a closed dialog is the end only when it had one question and the
    driver answered it.

    Returns:
        A check of one screen.

    """
    if answered and len(questions) == 1:
        return lambda current_screen: (
            ask_screen.review_open(current_screen) or not ask_screen.dialog_open(current_screen)
        )
    return ask_screen.review_open


def wait_for_next_step(ask_context: AskContext, *, answered: bool) -> tuple[str, bool]:
    """Wait for a question of the dialog, or for the end of the answers.

    Returns:
        The screen, and True when it shows the end of the answers.

    Raises:
        AskError: If the screen shows no question and no end.

    """
    ended = answers_end(ask_context.questions, answered=answered)
    screen, shown = screen_actions.poll_until(
        ask_context.screen_driver,
        ask_context.window_id,
        lambda current_screen: ended(current_screen) or (
            ask_screen.dialog_open(current_screen)
            and ask_screen.current_question(current_screen, ask_context.questions) is not None
        ),
        STEP_TIMEOUT_SECONDS,
        ask_context.sleep,
    )
    if not shown:
        message = "question"
        raise AskError(message, "no question and no review is on screen", screen=screen)
    return screen, ended(screen)


def wait_for_review_or_close(ask_context: AskContext) -> str:
    """Wait for the review pane, or for a closed dialog of one answered question.

    Returns:
        The final question or review screen.

    Raises:
        AskError: If neither state appears.

    """
    screen, ready = screen_actions.poll_until(
        ask_context.screen_driver,
        ask_context.window_id,
        answers_end(ask_context.questions, answered=True),
        SUBMIT_TIMEOUT_SECONDS,
        ask_context.sleep,
    )
    if not ready:
        message = "review"
        raise AskError(message, "neither the review pane nor submission appeared", screen=screen)
    return screen


def submit(ask_context: AskContext, screen: str) -> None:
    """Submit the review pane when it is open.

    Raises:
        AskError: If the dialog stays open after submission.

    """
    if not ask_screen.review_open(screen):
        return
    ask_navigation.cursor_to(ask_context, lambda row: row.label == SUBMIT_LABEL, "Submit answers")
    ask_context.screen_driver.send_key(ask_context.window_id, "enter")
    _screen, closed = screen_actions.poll_until(
        ask_context.screen_driver,
        ask_context.window_id,
        lambda current_screen: (
            not ask_screen.dialog_open(current_screen) and not ask_screen.review_open(current_screen)
        ),
        SUBMIT_TIMEOUT_SECONDS,
        ask_context.sleep,
    )
    if not closed:
        message = "submit"
        raise AskError(message, "the dialog is still open after Submit answers")

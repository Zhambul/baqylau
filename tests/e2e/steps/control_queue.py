# Copyright (c) 2026 Zhambyl Yermagambet
"""Steps that check durable queued prompts."""

from __future__ import annotations

import time
from typing import TYPE_CHECKING

from pytest_bdd import parsers, then

if TYPE_CHECKING:
    from api.application.models.preferences.composer_state_response import ComposerQueueResponse
    from tests.e2e.testkit.session_contexts import SessionControlContext

QUEUE_POLL_SECONDS = 0.05


@then(
    parsers.parse(
        'session "{session_name}" has control "{control_name}" queued as prompt '
        "'{text}' after a fresh application read",
    ),
)
def session_has_durable_queued_prompt(
    session_control_context: SessionControlContext,
    session_name: str,
    control_name: str,
    text: str,
) -> None:
    """Wait for one durable queued prompt.

    Raises:
        AssertionError: If the prompt does not arrive before the deadline.

    """
    expected = [(session_control_context.controls.get(control_name).request_id, text)]
    deadline = time.monotonic() + session_control_context.wait_policy.pipeline
    while True:
        queue = _queue(session_control_context, session_name)
        if queue is not None:
            messages = [(message.request_id, message.text) for message in queue.messages]
            if messages == expected:
                return
        if time.monotonic() >= deadline:
            message = f"queue does not contain {expected!r}"
            raise AssertionError(message)
        time.sleep(QUEUE_POLL_SECONDS)


@then(parsers.parse('session "{session_name}" has no queued prompts after a fresh application read'))
def session_has_no_durable_queued_prompts(
    session_control_context: SessionControlContext,
    session_name: str,
) -> None:
    """Wait until a session has no durable queued prompts.

    Baqylau removes a delivered prompt from the queue just after it stores the
    facts of the prompt. A read just after the answer can come before that
    (live e2e, 2026-11-24: the prompt and its answer came 18 ms apart).

    Raises:
        AssertionError: If the queue is not empty before the deadline.

    """
    deadline = time.monotonic() + session_control_context.wait_policy.pipeline
    while _queue(session_control_context, session_name) is not None:
        if time.monotonic() >= deadline:
            message = f"session {session_name!r} still has queued prompts"
            raise AssertionError(message)
        time.sleep(QUEUE_POLL_SECONDS)


def _queue(session_control_context: SessionControlContext, session_name: str) -> ComposerQueueResponse | None:
    return session_control_context.prompts.client.preferences.session_state(
        session_control_context.prompts.sessions.get(session_name),
    ).composer.queue

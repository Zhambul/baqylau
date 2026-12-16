# Copyright (c) 2026 Zhambyl Yermagambet
"""Steps that release active browser work."""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING

from pytest_bdd import parsers, when

from sdk.client import QuestionAnswer

PERMISSION_TIMEOUT = 20
BROWSER_ACTIVE_RELEASE = ".baqylau-browser-active-release"

if TYPE_CHECKING:
    from sdk.client import BaqylauClient
    from tests.e2e.testkit.references import Sessions


@when(parsers.parse('I release active browser work in session "{session_name}"'))
def release_active_browser_work(client: BaqylauClient, sessions: Sessions, session_name: str) -> None:
    """Release active browser work with the default marker."""
    working_directory = client.sessions.snapshot(sessions.get(session_name)).session_data.session.working_directory
    Path(working_directory, BROWSER_ACTIVE_RELEASE).write_text("release\n", encoding="utf-8")


@when(parsers.parse('I release active browser work in session "{session_name}" with marker "{marker}"'))
@when(parsers.parse('I release active work in session "{session_name}" with marker "{marker}"'))
def release_active_browser_work_with_marker(
    client: BaqylauClient,
    sessions: Sessions,
    session_name: str,
    marker: str,
) -> None:
    """Release active browser work with one marker."""
    working_directory = client.sessions.snapshot(sessions.get(session_name)).session_data.session.working_directory
    if marker == "release-grok-work.txt":
        _confirm_loop(client, sessions, session_name)
    Path(working_directory, marker).write_text("release\n", encoding="utf-8")


def _confirm_loop(client: BaqylauClient, sessions: Sessions, session_name: str) -> None:
    """Confirm only the exact wait loop in this temporary test session."""
    session = sessions.get(session_name)
    commands = (
        r"while [ ! -f release-grok-work.txt ]; do sleep 0.2; done; printf 'active-work-finished\n'",
        r"while [ ! -f release-grok-work.txt ]; do sleep 0.2; done; printf 'timed-work-finished\n'",
    )
    pending = client.sessions.watch(session).wait(
        "the test loop to request permission",
        lambda snapshot: next(
            (question for question in snapshot.questions() if question.pending
             and question.questions[0].question in commands), None,
        ),
        timeout=PERMISSION_TIMEOUT,
    )
    receipt = client.sessions.answer_question(
        session, attention_id=pending.attention_id, answers=(QuestionAnswer(("Allow once",), ""),),
    )
    assert receipt.outcome.status == "acknowledged", receipt

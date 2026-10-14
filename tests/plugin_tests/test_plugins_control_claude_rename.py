# Copyright (c) 2026 Zhambyl Yermagambet
"""A Claude rename with a draft in the composer is rejected, and no key is pressed."""

from pathlib import Path

from harness.models import controls as control_models
from harness.models.session import Session
from tests.fake_terminal import FakeTerminal
from tests.harness_names import CLAUDE_CODE_HARNESS
from tests.plugin_tests import (
    control_basic_support,
    control_driver_support,
    control_state_values,
    support_controls,
    vocabulary as fixture,
)

DRAFT_REFUSAL = (
    "the Claude composer has a draft, so the /rename command was not typed. Send or clear the draft, then try again"
)


def test_rename_with_a_draft_is_rejected(tmp_path: Path) -> None:
    """The rename is not typed, and the control answers with the reason and no server error.

    Before, the control cleared the draft and typed it again from the screen,
    and the screen read can lose part of the draft.
    """
    source = control_basic_support.session_event_source(tmp_path)
    source.write_text("", encoding=fixture.TEXT_ENCODING)
    session = Session(
        control_state_values.PRIMARY_SESSION,
        control_state_values.PRIMARY_ACTOR,
        control_basic_support.source_name(source),
        str(tmp_path),
    )
    request = control_models.RenameSession(
        session_id=session.session_id,
        request_id=control_state_values.PRIMARY_REQUEST,
        name="A new title",
    )
    terminal = FakeTerminal(screen_text=support_controls.claude_composer_screen("half a message"))

    outcome = control_driver_support.controller(CLAUDE_CODE_HARNESS).execute(
        request, support_controls.control_context(session, terminal.plugin()),
    )

    assert isinstance(outcome, control_models.ControlResult)
    assert (outcome.status, outcome.reason) == (fixture.REJECTED, DRAFT_REFUSAL)
    assert terminal.keys == []

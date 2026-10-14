# Copyright (c) 2026 Zhambyl Yermagambet
"""A long Codex message after a rewind is sent when the composer shows it on wrapped rows or as a paste."""

from __future__ import annotations

from functools import partial
from typing import TYPE_CHECKING

import pytest

from domain.ids import RequestId, SessionId
from harness.impl.codex.controls import controller as codexcontroller
from harness.models import controls as control_models
from tests.plugin_tests import (
    codex_screen_support as screens,
    control_rewind_support,
    control_state_values as state_values,
    support_controls,
    support_values,
)
from tests.plugin_tests.control_codex_submit_support import send_rewind_key

if TYPE_CHECKING:
    from collections.abc import Iterator
    from pathlib import Path

LONG_MESSAGE = (
    "Keep the parser change, but move the new validation into its own module "
    "and add a test for the empty input case."
)
# Codex shows a paste of more than 1000 characters as one placeholder.
LARGE_MESSAGE = (f"{LONG_MESSAGE} " * 10).strip()
REWOUND_SESSION = SessionId("old-session")
NEW_ROLLOUT = "codex-home/sessions/2026/08/28/rollout-2026-08-28T20-00-00-new-session.jsonl"


@pytest.fixture
def rewind_expected() -> Iterator[None]:
    """Mark the next send of the old session as the send after a rewind."""
    codexcontroller.rewind_continuity.expect(REWOUND_SESSION, state_values.PRIMARY_WINDOW)
    yield
    codexcontroller.rewind_continuity.release(REWOUND_SESSION)


@pytest.mark.usefixtures("rewind_expected")
def test_long_message_after_rewind_is_sent(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """Press Enter after the rewind when the composer shows the message on wrapped rows."""
    outcome = _send_after_rewind(monkeypatch, tmp_path, LONG_MESSAGE)

    assert outcome.status != control_models.ControlAcknowledgement.REJECTED


@pytest.mark.usefixtures("rewind_expected")
def test_large_message_after_rewind_is_sent(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """Press Enter after the rewind when the composer shows the message as a paste placeholder.

    Before, the words of the message were never on the screen, so the send
    was rejected after 3 seconds, and the text stayed in the composer.
    """
    outcome = _send_after_rewind(monkeypatch, tmp_path, LARGE_MESSAGE)

    assert outcome.status != control_models.ControlAcknowledgement.REJECTED


def _send_after_rewind(monkeypatch: pytest.MonkeyPatch, tmp_path: Path, text: str) -> control_models.ControlOutcome:
    control_fixture = control_rewind_support.rewind_control_fixture(monkeypatch, tmp_path)
    terminal = control_fixture.terminal
    native_key = type(terminal).send_key.__get__(terminal)
    terminal.screen_text = screens.wrapped_composer("")
    monkeypatch.setattr(terminal, "insert_text", partial(screens.insert_wrapped, terminal))
    monkeypatch.setattr(terminal, "send_key", partial(send_rewind_key, native_key, tmp_path / NEW_ROLLOUT, terminal))
    request = control_models.SendText(REWOUND_SESSION, RequestId("request-one"), text=text)
    return support_values.controller_of(control_fixture.plugin).execute(
        request, support_controls.control_context(control_fixture.session, terminal.plugin()),
    )

# Copyright (c) 2026 Zhambyl Yermagambet
"""Codex controls read the history page that continues a session after a rewind.

Codex 0.156 continues a session in a page file `<session id>_<page id>`
after a rewind, and the session keeps its first file.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from harness.impl.codex.controls import (
    controller_interrupt,
    controller_interrupt_delivery,
    controller_send_state,
    controller_timeouts,
)
from harness.impl.codex.plugin import build_plugin
from harness.models import controls as control_models
from harness.models.session import Session
from harness.runtime import HarnessRuntimeConfig
from tests.fake_terminal import FakeTerminal
from tests.plugin_tests import (
    control_state_values as state_values,
    support_controls,
    support_values,
    vocabulary as fixture,
)

if TYPE_CHECKING:
    from collections.abc import Callable
    from pathlib import Path

    import pytest

REWOUND_SESSION = "01a0dbf0-53f0-7cd3-9c04-d6c517eb26e2"
NEXT_PROMPT = "Now add a test for the parser."
HEADER_RECORD = f'{{"type":"session_meta","payload":{{"id":"{REWOUND_SESSION}"}}}}\n'
PROMPT_RECORD = (
    '{"type":"response_item","payload":{"type":"message","role":"user",'
    f'"content":[{{"type":"input_text","text":"{NEXT_PROMPT}"}}]}}}}\n'
)
ABORT_RECORD = '{"type":"event_msg","payload":{"type":"turn_aborted","turn_id":"turn-two","reason":"interrupted"}}\n'
WORKING_SCREEN = "\u2022 Working (12s \u2022 esc to interrupt)\n\n\u203a Ask Codex to do anything"


class _WritesToPage[Result]:
    """Run a terminal action, then write the record that Codex writes into the page for it."""

    def __init__(self, page: Path, codex_record: str, action: Callable[..., Result]) -> None:
        self.page = page
        self.codex_record = codex_record
        self.action = action

    def __call__(self, *arguments: object) -> Result:
        action_result = self.action(*arguments)
        with self.page.open("a", encoding=fixture.TEXT_ENCODING) as rollout:
            rollout.write(self.codex_record)
        return action_result


def test_send_after_rewind_page_is_confirmed(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """Confirm a send that Codex writes into the page.

    Before, the send read only the first file when the rewind was more than
    10 minutes old or the daemon restarted, so each send was INDETERMINATE.
    """
    session, page = _rewound_session(tmp_path)
    submit = _WritesToPage(page, PROMPT_RECORD, controller_send_state.submit_message)
    monkeypatch.setattr(controller_send_state, "submit_message", submit)
    monkeypatch.setattr(controller_timeouts, "SEND_CONFIRM_TIMEOUT_SECONDS", 0.5)
    terminal = FakeTerminal(screen_text=fixture.ASK_CODEX_TO_DO_ANYTHING_TEXT)

    outcome = support_values.controller_of(build_plugin(_codex_config(tmp_path))).execute(
        control_models.SendText(session.session_id, state_values.PRIMARY_REQUEST, text=NEXT_PROMPT),
        support_controls.control_context(session, terminal.plugin()),
    )

    assert isinstance(outcome, control_models.MessageDeliveryResult), outcome
    assert outcome.status == fixture.SENT


def test_stop_after_rewind_page_is_corroborated(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """Corroborate a stop from the abort that Codex writes into the page.

    Before, the stop read only the first file, so it returned
    "turn_aborted was not observed".
    """
    monkeypatch.setattr(controller_interrupt_delivery, "INTERRUPT_CONFIRMATION_TIMEOUT_SECONDS", 1.0)
    session, page = _rewound_session(tmp_path)
    terminal = FakeTerminal(screen_text=WORKING_SCREEN)
    monkeypatch.setattr(terminal, "send_key", _WritesToPage(page, ABORT_RECORD, terminal.send_key))

    outcome = controller_interrupt.InterruptHandler(_codex_config(tmp_path))(
        control_models.Interrupt(session.session_id, state_values.PRIMARY_REQUEST),
        support_controls.control_context(session, terminal.plugin(), lead_active=True),
    )

    assert outcome.status == control_models.ControlAcknowledgement.ACKNOWLEDGED
    assert outcome.corroborated


def _codex_config(tmp_path: Path) -> HarnessRuntimeConfig:
    return HarnessRuntimeConfig("codex", tmp_path / "codex-home")


def _rewound_session(tmp_path: Path) -> tuple[Session, Path]:
    day = tmp_path / "codex-home" / "sessions" / "2026" / "10" / "15"
    day.mkdir(parents=True)
    lead = day / f"rollout-2026-10-15T12-19-15-{REWOUND_SESSION}.jsonl"
    page = day / f"rollout-2026-10-15T12-29-21-{REWOUND_SESSION}_01a0dbf0-6b31-77f0.jsonl"
    for path in (lead, page):
        path.write_text(HEADER_RECORD, encoding=fixture.TEXT_ENCODING)
    session = Session(state_values.PRIMARY_SESSION, state_values.PRIMARY_ACTOR, str(lead), str(tmp_path))
    return session, page

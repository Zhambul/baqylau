# Copyright (c) 2026 Zhambyl Yermagambet
"""An OpenCode2 native command goes in only when OpenCode2 does not work.

A command that comes while OpenCode2 works is queued, and it runs only after
the work. The turn of a session ends before the work after it, such as the
session title. On a busy computer a queued /compact started later than the
control waited: "native compaction did not start".
"""

from __future__ import annotations

from threading import Timer
from typing import TYPE_CHECKING

import pytest

from domain import ids as domain_ids
from harness.impl.opencode2 import compact, native_commands
from harness.models import controls
from harness.models.session import Session
from tests.fake_terminal import FakeTerminal
from tests.plugin_tests import support_controls, vocabulary as fixture

if TYPE_CHECKING:
    from pathlib import Path

SESSION_ID = domain_ids.SessionId("ses_busyCommand")
LEAD_ID = domain_ids.ActorId("ses_busyCommand:lead")
COMPACT_REQUEST = controls.Compact(SESSION_ID, domain_ids.RequestId("compact-1"))
SHORT_WAIT_SECONDS = 0.2
# The work ends long before this time, and the wait ends with the work.
LONG_WAIT_SECONDS = 5
IDLE_SCREEN = "  ┃\n  ┃\n  ┃  Build · DeepSeek V4.1 Flash OpenCode Go · low"
WORKING_SCREEN = f"{IDLE_SCREEN}\n   ⬝⬝⬝■■■■■ esc interrupt      shift+tab agents  ctrl+p commands"


@pytest.fixture(autouse=True)
def _short_waits(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(compact, "CONFIRM_SECONDS", SHORT_WAIT_SECONDS)
    monkeypatch.setattr(native_commands, "IDLE_SECONDS", SHORT_WAIT_SECONDS)


def _compact(tmp_path: Path, terminal: FakeTerminal) -> controls.ControlResult:
    log = tmp_path / f"{SESSION_ID}.jsonl"
    log.write_text("", encoding=fixture.TEXT_ENCODING)
    session = Session(SESSION_ID, LEAD_ID, str(log), str(tmp_path))
    context = support_controls.control_context(session, terminal.plugin())
    return compact.CompactHandler()(COMPACT_REQUEST, context)


def test_command_waits_for_the_work_to_end(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """A command that comes while OpenCode2 works goes in after the work."""
    monkeypatch.setattr(native_commands, "IDLE_SECONDS", LONG_WAIT_SECONDS)
    terminal = FakeTerminal(screen_text=WORKING_SCREEN)
    Timer(SHORT_WAIT_SECONDS / 2, setattr, (terminal, "screen_text", IDLE_SCREEN)).start()

    _compact(tmp_path, terminal)

    assert [text for _window, text, _mode in terminal.submitted] == ["/compact"]


def test_command_is_refused_while_opencode_works(tmp_path: Path) -> None:
    """A command does not go in while OpenCode2 works for all of the wait."""
    terminal = FakeTerminal(screen_text=WORKING_SCREEN)

    outcome = _compact(tmp_path, terminal)

    assert outcome.status == fixture.REJECTED
    assert outcome.reason == "OpenCode2 still works, so /compact was not typed"
    assert terminal.submitted == []

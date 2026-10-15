# Copyright (c) 2026 Zhambyl Yermagambet
"""A launch is confirmed by what the launcher sees, not by the pane that comes later.

The session tag of a window comes after the hook, the engine and the pane. A
launch that waited for it was rejected while the agent ran, and the dashboard
then offered the same prompt again: a second click started a second agent.
"""

from __future__ import annotations

from dataclasses import replace

import pytest

from domain.ids import HarnessName, SessionId
from harness.impl.claude_code import startup
from harness.impl.codex import launcher as codex_launcher
from harness.models.launch import LaunchRequest
from terminal.models.values import SESSION_WINDOW_TAG, WindowProcess
from tests.fake_terminal import FakeTerminal, window
from tests.harness_names import OPENCODE_HARNESS
from tests.plugin_tests import vocabulary as fixture
from tests.plugin_tests.support_launch import CLAUDE_CODE_HARNESS, CODEX_HARNESS, _test_launcher

SHORT_WAIT_SECONDS = 0.2
PROMPT_MARK = "\u276f"
RULE_COLUMNS = 40
RULE = "\u2500" * RULE_COLUMNS
LOGIN_TEXT_PROMPT = 'the launch says "Select login method:" after an update; find why'
RESUMED_SESSION = SessionId(fixture.SESSION_ONE_ID)
CLAUDE_RESUME = (fixture.CLAUDE, "--dangerously-skip-permissions", "--resume", fixture.SESSION_ONE_ID)
CODEX_RESUME = (fixture.CODEX_HARNESS, "resume", fixture.SESSION_ONE_ID, "-C", fixture.WORK_PATH)
OPENCODE_RESUME = ("opencode", "--standalone", "--session", fixture.SESSION_ONE_ID, "--prompt", fixture.HELLO)
RESUMES = ((CLAUDE_CODE_HARNESS, CLAUDE_RESUME), (CODEX_HARNESS, CODEX_RESUME), (OPENCODE_HARNESS, OPENCODE_RESUME))


@pytest.fixture(autouse=True)
def short_startup(monkeypatch: pytest.MonkeyPatch) -> None:
    """Make a launch that waits for its start fail fast."""
    monkeypatch.setattr(startup, "STARTUP_TIMEOUT_SECONDS", SHORT_WAIT_SECONDS)
    monkeypatch.setattr(codex_launcher, "STARTUP_TIMEOUT_SECONDS", SHORT_WAIT_SECONDS)


def _claude_main_screen(prompt: str) -> str:
    # A real screen of the audit log: Claude answered, but the session tag came
    # after the startup limit.
    return "\n".join((
        " \u2590\u259b\u2588\u2588\u2588\u259b\u2588   Claude Code v2.1.275",
        f"{PROMPT_MARK} {prompt}",
        "",
        "\u23fa Hi! What can I help you with?",
        RULE,
        PROMPT_MARK,
        RULE,
        "  -- INSERT -- \u23f5\u23f5 bypass permissions on (shift+tab to cycle) \xb7 \u2190 1 agent",
    ))


@pytest.mark.parametrize("prompt", [fixture.HELLO, LOGIN_TEXT_PROMPT])
def test_claude_main_screen_confirms_the_launch(prompt: str) -> None:
    """Confirm the launch when Claude shows its main screen, also before the session tag.

    A login text in the prompt is not a login screen.
    """
    screen = _claude_main_screen(prompt)
    terminal = FakeTerminal(windows=[window(fixture.WINDOW_TWO_ID)], screen_text=screen)
    request = LaunchRequest(fixture.WORK_PATH, prompt, None, None, None, None)

    launched = _test_launcher(CLAUDE_CODE_HARNESS, terminal).launch(request)

    assert (launched.status, launched.window_id) == (fixture.STARTED, fixture.WINDOW_TWO_ID)


@pytest.mark.parametrize(("harness", "command"), RESUMES)
def test_second_resume_is_refused(harness: HarnessName, command: tuple[str, ...]) -> None:
    """Refuse a second resume while a window runs the CLI of the session, also before its tag."""
    process = WindowProcess(process_id=1, command=command)
    running = replace(window(fixture.WINDOW_TWO_ID), processes=(process,))
    terminal = FakeTerminal(windows=[running])
    request = LaunchRequest(fixture.WORK_PATH, fixture.HELLO, None, None, None, RESUMED_SESSION)

    refused = _test_launcher(harness, terminal).launch(request)

    assert (refused.status, refused.reason) == (fixture.REJECTED, "session is already live")
    assert not terminal.opened_tabs


@pytest.mark.parametrize("harness", [CLAUDE_CODE_HARNESS, CODEX_HARNESS, OPENCODE_HARNESS])
def test_tagged_live_session_resume_is_refused(harness: HarnessName) -> None:
    """Refuse a resume of a session that a tagged window runs.

    Before, the OpenCode2 launcher had no such check, and it opened a second
    OpenCode2 process for the live session.
    """
    tagged = window(fixture.WINDOW_TWO_ID, tags={SESSION_WINDOW_TAG: fixture.SESSION_ONE_ID})
    terminal = FakeTerminal(windows=[tagged])
    request = LaunchRequest(fixture.WORK_PATH, fixture.HELLO, None, None, None, RESUMED_SESSION)

    refused = _test_launcher(harness, terminal).launch(request)

    assert (refused.status, refused.reason) == (fixture.REJECTED, "session is already live")
    assert not terminal.opened_tabs


@pytest.mark.parametrize(("harness", "command"), RESUMES)
def test_resume_after_the_cli_moved_on(harness: HarnessName, command: tuple[str, ...]) -> None:
    """Allow a resume when the CLI that resumed the session now shows another session.

    `/clear`, `/resume` and Codex `/new` keep the process, so its command line
    still names the old session. The window tag names the session that the
    window shows now.
    """
    process = WindowProcess(process_id=1, command=command)
    moved_on = replace(
        window(fixture.WINDOW_TWO_ID, tags={SESSION_WINDOW_TAG: fixture.SESSION_NEW_ID}),
        processes=(process,),
    )
    terminal = FakeTerminal(windows=[moved_on])
    request = LaunchRequest(fixture.WORK_PATH, fixture.HELLO, None, None, None, RESUMED_SESSION)

    launched = _test_launcher(harness, terminal).launch(request)

    assert launched.reason != "session is already live"
    assert terminal.opened_tabs

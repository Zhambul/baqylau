# Copyright (c) 2026 Zhambyl Yermagambet
"""Check Grok hook translation and terminal launch without a live account."""

from __future__ import annotations

from dataclasses import replace
from typing import TYPE_CHECKING

import pytest

from domain import content, event_conversation, event_session, event_shell, ids, outcomes
from harness.impl.grok import gateway, launcher, translator
from harness.models import catalog, hooks, launch, raw_events, runtime, translation_stages
from tests.fake_terminal import FakeTerminal

if TYPE_CHECKING:
    from pathlib import Path


CLI = "grok"
SESSION = ids.SessionId("00000000-0000-4000-8000-000000000033")


def _hook(directory: Path, fields: str) -> raw_events.RawEvent:
    payload = (
        f'{{"session_id":"{SESSION}","timestamp":"2026-12-14T08:30:00Z","cwd":"/work",{fields}}}'
    ).encode()
    request = hooks.HarnessHookRequest(payload, None, None, None, None)
    delivery = gateway.GrokHooks(directory).receive_hook(request).raw_events[0]
    assert delivery.payload == payload
    return delivery


def test_session_and_activity_passes(tmp_path: Path) -> None:
    """Keep the original session identity and emit each event once."""
    reader = translator.GrokTranslator()
    start = _hook(tmp_path, '"hook_event_name":"SessionStart"')
    prompt = _hook(tmp_path, '"hook_event_name":"UserPromptSubmit","promptId":"one","prompt":"read"')
    assert not reader.translate(start, translation_stage=translation_stages.TranslationStage.ACTIVITY).canonical_events
    stage = translation_stages.TranslationStage.LIFECYCLE
    assert not reader.translate(prompt, translation_stage=stage).canonical_events
    events = reader.translate(start, translation_stage=stage).canonical_events
    assert isinstance(events[0].payload, event_session.SessionStarted)
    with pytest.raises(ValueError, match="another session"):
        reader.translate(replace(start, session_id=ids.SessionId("another")))


def test_reply_and_replay(tmp_path: Path) -> None:
    """Match the reply to its prompt on each replay."""
    reader = translator.GrokTranslator()
    stop = _hook(tmp_path, '"hook_event_name":"Stop","promptId":"one","last_assistant_message":"done"')
    answer, finish = reader.translate(stop).canonical_events
    assert answer.turn_id == finish.turn_id == "one"
    assert isinstance(answer.payload, event_conversation.MessageCreated)
    assert answer.payload.content == content.TextContent("done")
    assert finish.payload == event_conversation.TurnFinished(answer.payload.message_id, outcomes.Outcome.SUCCEEDED)
    assert reader.separate_translator().translate(stop).canonical_events == (answer, finish)


@pytest.mark.parametrize(("fields", "expected"), [
    ('"hook_event_name":"StopFailure","error":"rate_limit"',
     event_conversation.TurnFinished(None, outcomes.Outcome.FAILED)),
    ('"hook_event_name":"StopCancelled","reason":"user_interrupt"', event_conversation.TurnAborted("user_interrupt")),
])
def test_failed_turn_and_shutdown(
    tmp_path: Path, fields: str, expected: event_conversation.TurnFinished | event_conversation.TurnAborted,
) -> None:
    """Keep the original outcome when a shutdown notice follows."""
    reader = translator.GrokTranslator()
    failed = _hook(tmp_path, fields)
    shutdown = _hook(tmp_path, '"hook_event_name":"Stop","reason":"shutdown"')
    event = reader.translate(failed).canonical_events[0]
    assert event.payload == expected
    assert not reader.translate(shutdown).canonical_events


def test_shell_result(tmp_path: Path) -> None:
    """Match the native command to its byte output and exit code."""
    tool = '"tool_name":"run_terminal_command","tool_use_id":"call","tool_input":{"command":"false"}'
    start = _hook(tmp_path, f'"hook_event_name":"PreToolUse",{tool}')
    end = _hook(tmp_path, f'"hook_event_name":"PostToolUse",{tool},"tool_response":{{"output":[65],"exit_code":1}}')
    command = translator.GrokTranslator().translate(start).canonical_events[0]
    result = translator.GrokTranslator().translate(end).canonical_events[0]
    assert isinstance(command.payload, event_shell.ShellStarted)
    assert result.payload == event_shell.ShellFinished(
        command.payload.shell_id, outcomes.Outcome.FAILED, content.TextContent("A"), 1,
    )


def test_launch_and_resume(tmp_path: Path) -> None:
    """Preserve the CLI default and keep prompt text separate from options."""
    config = runtime.HarnessRuntimeConfig(CLI, tmp_path)
    terminal = FakeTerminal()
    driver = launcher.GrokLauncher(config, terminal.plugin(), ())
    request = launch.LaunchRequest("/work", "--help", launcher.CLI_DEFAULT.model_name, None, None, None)
    assert driver.launch(request).status == launch.LaunchStatus.STARTED
    assert terminal.opened_tabs[0].command == (CLI, "--", "--help")
    resume = replace(request, initial_text=None, model="muse-ember-1.1", resume_session_id=SESSION)
    assert driver.launch(resume).status == launch.LaunchStatus.STARTED
    assert terminal.opened_tabs[-1].command == (CLI, "--resume", SESSION, "--model", "muse-ember-1.1")


def test_missing_model_cache(tmp_path: Path) -> None:
    """Offer the CLI default before Grok writes its model list."""
    menu = launcher.GrokCatalog(runtime.HarnessRuntimeConfig(CLI, tmp_path))
    assert menu.read(catalog.QueryContext(None, None)).models == (launcher.CLI_DEFAULT,)

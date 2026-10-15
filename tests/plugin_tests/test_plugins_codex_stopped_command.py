# Copyright (c) 2026 Zhambyl Yermagambet
"""A stopped Codex command whose process ends later keeps one shell."""

from __future__ import annotations

from typing import TYPE_CHECKING

from domain import event_shell, outcomes
from harness.impl.codex.canonical.translator import CodexCanonicalTranslator
from tests.plugin_tests import codex_rollout_support as lines, vocabulary as fixture
from tests.plugin_tests.support_events import payloads

if TYPE_CHECKING:
    from pathlib import Path

    from domain.event_base import EventPayload
    from harness.models.raw_events import TranslationResult
    from tests.plugin_tests.support_values import JsonValue

COMMAND = "sleep 60; echo should-not-finish"


def test_stopped_command_keeps_one_shell(tmp_path: Path) -> None:
    """Keep one shell for a stopped command whose process ends later.

    A stop does not stop the process. When it ends, Codex writes its
    CommandExecution item in the turn of the stopped call. Before, the item
    found no open shell and started a second shell for the same command.
    """
    rollout = lines.rollout_lines(tmp_path, [
        lines.task_started(fixture.TURN_ONE_ID),
        lines.exec_call(fixture.SLEEP_ONE, fixture.TURN_ONE_ID, COMMAND),
        _aborted_output(),
        _turn_aborted(),
        lines.command_completed("30161", fixture.TURN_ONE_ID, COMMAND),
    ])
    translator = CodexCanonicalTranslator()

    translations = [translator.translate(line) for line in rollout]

    started = _found(translations, event_shell.ShellStarted)
    finished = _found(translations, event_shell.ShellFinished)
    assert [shell.shell_id for shell in started] == [shell.shell_id for shell in finished]
    assert [shell.outcome for shell in finished] == [outcomes.Outcome.CANCELLED]
    assert translations[-1].canonical_events == ()


def _aborted_output() -> JsonValue:
    return {
        fixture.TYPE_FIELD: fixture.RESPONSE_ITEM,
        fixture.PAYLOAD_FIELD: {
            fixture.TYPE_FIELD: fixture.CUSTOM_TOOL_CALL_OUTPUT_ID,
            fixture.CALL_ID_FIELD: fixture.SLEEP_ONE,
            fixture.OUTPUT_FIELD: "aborted by user after 0.7s",
        },
    }


def _turn_aborted() -> JsonValue:
    return {
        fixture.TYPE_FIELD: fixture.EVENT_MSG_ID,
        fixture.PAYLOAD_FIELD: {
            fixture.TYPE_FIELD: fixture.TURN_ABORTED_ID,
            fixture.TURN_ID_FIELD: fixture.TURN_ONE_ID,
            fixture.REASON_FIELD: fixture.INTERRUPTED,
        },
    }


def _found[Payload: EventPayload](translations: list[TranslationResult], payload_type: type[Payload]) -> list[Payload]:
    return [event.payload for translation in translations for event in payloads(translation, payload_type)]

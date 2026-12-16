# Copyright (c) 2026 Zhambyl Yermagambet
"""Locate a copy of each captured call's own output, and give its chunks as call facts."""

from pathlib import Path

import pytest

from domain import event_shell_calls, ids as domain_ids, shells, work_state
from engine.interpret.output_source import ShellOutputRawEventSource
from harness.impl.claude_code import call_copy_paths, shell
from harness.impl.claude_code.canonical.records import HookPayload
from harness.impl.claude_code.canonical.translator import ClaudeCanonicalTranslator
from harness.impl.claude_code.hooks import foreground
from harness.models.hooks import ShellCapture
from tests.plugin_tests import vocabulary as fixture
from tests.plugin_tests.hook_common_support import encoded_json_document
from tests.test_claude_output_copy import TRANSCRIPT, _transcript

CAPTURES = (ShellCapture("adapters", frozenset(("vault",))),)
OFFSET = 7
OWN_OUTPUT = "own output\n"
WRAPPED_COPIES = 4


def test_prepare_locates_each_call_copy(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """A bypass-mode command gets the shell copy and one copy for each captured call, with the call's offset."""
    monkeypatch.setenv(fixture.CLAUDE_CONFIG_DIR_ENV, str(tmp_path / fixture.CLAUDE))
    document = {
        fixture.SESSION_ID_FIELD: fixture.SESSION_ONE_ID,
        fixture.CWD_FIELD: str(tmp_path),
        fixture.TOOL_USE_ID_FIELD: fixture.COMMAND_ONE,
        fixture.TOOL_INPUT_FIELD: {fixture.COMMAND_FIELD: "adapters logs | head -2"},
        fixture.PERMISSION_MODE_FIELD: fixture.BYPASS_PERMISSIONS_MODE,
    }

    prepared = foreground.prepare(HookPayload.model_validate(document), encoded_json_document(document), CAPTURES)

    assert prepared is not None
    shell_copy, call_copy = prepared.locations
    assert (shell_copy.call_offset, call_copy.call_offset) == (None, 0)
    assert call_copy_paths.call_offset_of(call_copy.source_path) == 0
    assert prepared.reply.count(b"tee -a") == WRAPPED_COPIES
    assert Path(call_copy.source_path).exists()


def test_a_call_copy_after_the_result_is_kept(tmp_path: Path) -> None:
    """Claude Code's result makes the shell copy old, but not the copy of a call's own output."""
    copy_path = _call_copy(tmp_path)

    payloads = _payloads(*_transcript(TRANSCRIPT), *_chunks(copy_path))

    calls = [payload for payload in payloads if isinstance(payload, event_shell_calls.ShellCallProgressed)]
    assert [payload.call_offset for payload in calls] == [OFFSET]
    assert getattr(calls[0].content, "text", None) == OWN_OUTPUT


def _call_copy(folder: Path) -> Path:
    shell_copy = str(shell.output_copy_folder(folder) / "session" / "command.out")
    copy_path = Path(call_copy_paths.call_copy_path(shell_copy, OFFSET))
    copy_path.parent.mkdir(parents=True)
    copy_path.write_text(OWN_OUTPUT, encoding="utf-8")
    return copy_path


def _payloads(*observed: object) -> list[object]:
    translator = ClaudeCanonicalTranslator()
    translated = [translator.translate(raw).canonical_events for raw in observed]  # type: ignore[arg-type]
    return [fact.payload for facts in translated for fact in facts]


def _chunks(copy_path: Path) -> tuple[object, ...]:
    following = shells.ShellOutputFollowing(
        session_id=domain_ids.SessionId("session-one"), shell_id=domain_ids.ShellId("toolu_01PohN8ENS7khccCdmvq55mq"),
        harness=domain_ids.HarnessName("claude_code"), actor_id=domain_ids.ActorId("session-one:lead"),
        parent_actor_id=None, source_path=str(copy_path), chunk_source_type="foreground_output", delete_source=False,
        initial_size=0, initial_modified_at=0, wait_for_source_change=False,
        until=work_state.ShellFollowUntil.SHELL_FINISHED, state=shells.ShellFollowState.FINISHING, created_at=1,
    )
    # A following that has output does not change its repository in this read.
    return ShellOutputRawEventSource(following, shell_output_repository=None).read(None)  # type: ignore[arg-type]

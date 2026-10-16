# Copyright (c) 2026 Zhambyl Yermagambet
"""Read only the native records that an OpenCode2 control needs, with the result of a full read."""

from __future__ import annotations

from functools import partial
from typing import TYPE_CHECKING

from domain import ids as domain_ids
from harness import file_blocks
from harness.impl.opencode2 import background_control, native_records, permission_answer, question_records, rewind
from harness.models import controls
from harness.models.session import Session
from tests.fake_terminal import FakeTerminal
from tests.plugin_tests import support_controls

if TYPE_CHECKING:
    from pathlib import Path

    import pytest

BLOCK_SETTING = "BLOCK_BYTES"
SMALL_BLOCK_BYTES = 61
FILLER_COUNT = 30
ENCODING = "utf-8"
ROOT = "ses_root"
CHILD = "ses_child"
NO_VALUE = "null"
RECORD = (
    '{"event":{"id":"%s","type":"%s","data":%s},"session":{"id":"%s","location":{"directory":"/w"}%s},'
    '"prompt":%s,"tool":%s}\n'
)
CHILD_PARENT = f',"parentID":"{ROOT}"'
SHELL_TOOL = '{"name":"shell","input":{"command":"sleep 9","background":false}}'
CALLED = "session.tool.called"
TARGET = "msg_target"
PERMISSION = "per_one"
PROMPT_TEXT = "Say hi."
REQUEST_ID = domain_ids.RequestId("request-one")
SESSION_ID = domain_ids.SessionId(ROOT)
ACKNOWLEDGED = controls.ControlAcknowledgement.ACKNOWLEDGED
REJECTED = controls.ControlAcknowledgement.REJECTED
FILLER_NAMES = tuple(f"evt_f{index}" for index in range(FILLER_COUNT))
FILLER_RECORD = RECORD.replace('"prompt":%s,"tool":%s', '"prompt":null,"tool":null')
FILLER_FIELDS = tuple((name, "session.text.delta", "{}", ROOT, "") for name in FILLER_NAMES)
FILLER = tuple(FILLER_RECORD % fields for fields in FILLER_FIELDS)
INBOX = f'{{"inboxID":"{TARGET}"}}'
PROMPT = RECORD % ("evt_prompt", "session.inbox.delivered", INBOX, ROOT, "", f'"{PROMPT_TEXT} "', NO_VALUE)
CHILD_PROMPT = RECORD % ("evt_child", "session.inbox.delivered", INBOX, CHILD, CHILD_PARENT, '"child"', NO_VALUE)
ASKED = RECORD % ("evt_asked", "permission.asked", f'{{"id":"{PERMISSION}"}}', ROOT, "", NO_VALUE, NO_VALUE)
REPLY = f'{{"requestID":"{PERMISSION}","reply":"once"}}'
REPLIED = RECORD % ("evt_replied", "permission.replied", REPLY, ROOT, "", NO_VALUE, NO_VALUE)
SHELL_ONE = '{"id":"one"}'
FIRST_SHELL = RECORD % ("evt_one", CALLED, SHELL_ONE, ROOT, "", NO_VALUE, SHELL_TOOL)
FIRST_SHELL_END = RECORD % ("evt_one_end", "session.tool.success", SHELL_ONE, ROOT, "", NO_VALUE, SHELL_TOOL)
CHILD_SHELL = RECORD % ("evt_two", CALLED, '{"id":"two"}', CHILD, CHILD_PARENT, NO_VALUE, SHELL_TOOL)
LOG_HEAD = "".join((PROMPT, *FILLER, CHILD_PROMPT))
# The last line has no line feed yet.
LOG_WITH_PARTIAL_LINE = LOG_HEAD + FILLER[0] + FILLER[1].rstrip()
OPEN_SHELL = RECORD % ("evt_three", CALLED, '{"id":"three"}', ROOT, "", NO_VALUE, SHELL_TOOL)


def _context(path: Path, *, lead_active: bool = True) -> controls.ControlContext:
    lead = domain_ids.ActorId(f"{ROOT}:lead")
    session = Session(SESSION_ID, lead, str(path), str(path.parent))
    return support_controls.control_context(session, FakeTerminal().plugin(), lead_active=lead_active)


def _keep_text(restored: list[str], *restore_arguments: object) -> None:
    restored.append(str(restore_arguments[-1]))


def _append(path: Path, line: str) -> None:
    with path.open("a", encoding=ENCODING) as sink:
        sink.write(line)


def test_readers_start_at_the_newest_record(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Read from the newest complete record backwards, and a text with an escape as each record."""
    monkeypatch.setattr(file_blocks, BLOCK_SETTING, SMALL_BLOCK_BYTES)
    path = tmp_path / f"{ROOT}.jsonl"
    path.write_text(LOG_WITH_PARTIAL_LINE, encoding=ENCODING)
    name = str(path)

    newest = native_records.last_root_record(name)
    with_target = [record.event.id for record in native_records.last_records_with(name, TARGET)]

    assert newest is not None
    assert newest.event.id == FILLER_NAMES[0]
    assert with_target == ["evt_child", "evt_prompt"]
    assert len(list(native_records.last_records_with(name, 'a"b'))) == FILLER_COUNT + 3
    assert native_records.last_position(name) == str(len(LOG_HEAD))


def test_rewind_finds_a_far_prompt(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Put back the root prompt with the ID, far back in the log, and not a child prompt with the ID."""
    monkeypatch.setattr(file_blocks, BLOCK_SETTING, SMALL_BLOCK_BYTES)
    path = tmp_path / f"{ROOT}.jsonl"
    path.write_text(LOG_HEAD, encoding=ENCODING)
    restored: list[str] = []
    monkeypatch.setattr(rewind, "_restore", partial(_keep_text, restored))
    request = controls.ApplyRewind(
        session_id=SESSION_ID, request_id=REQUEST_ID, target_message_id=domain_ids.MessageId(TARGET),
        target_text=PROMPT_TEXT, newer_prompt_count=0, mode="conversation",
    )

    result = rewind.ApplyRewindHandler()(request, _context(path, lead_active=False))

    assert (result.status, result.restored_text, restored) == (ACKNOWLEDGED, PROMPT_TEXT, [PROMPT_TEXT])


def test_permission_answers_a_waiting_request(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Answer a far request that waits, and refuse it after a later record answered it."""
    monkeypatch.setattr(file_blocks, BLOCK_SETTING, SMALL_BLOCK_BYTES)
    path = tmp_path / f"{ROOT}.jsonl"
    path.write_text("".join((ASKED, *FILLER)), encoding=ENCODING)
    monkeypatch.setattr(permission_answer, "_send", lambda *_arguments: _append(path, REPLIED))
    request = controls.AnswerQuestion(
        session_id=SESSION_ID, request_id=REQUEST_ID,
        attention_id=domain_ids.AttentionId(PERMISSION), decision=controls.AnswerDecision.ANSWER,
    )
    answers = (question_records.AnswerDraft(selected=("Allow once",)),)

    first = permission_answer.submit(request, _context(path), answers)
    second = permission_answer.submit(request, _context(path), answers)

    assert (first.status, second.status) == (ACKNOWLEDGED, REJECTED)


def test_background_needs_an_open_root_shell(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Find a root foreground shell that runs, and not a shell that ended or a shell of a child.

    The log names no native server, so the request for an open shell fails.
    """
    monkeypatch.setattr(file_blocks, BLOCK_SETTING, SMALL_BLOCK_BYTES)
    path = tmp_path / f"{ROOT}.jsonl"
    ended = "".join((FIRST_SHELL, *FILLER, FIRST_SHELL_END, CHILD_SHELL))
    path.write_text(ended, encoding=ENCODING)
    request = controls.Background(session_id=SESSION_ID, request_id=REQUEST_ID)

    without_shell = background_control.BackgroundHandler()(request, _context(path))
    _append(path, OPEN_SHELL)
    with_shell = background_control.BackgroundHandler()(request, _context(path))

    assert (without_shell.status, with_shell.status) == (REJECTED, controls.ControlAcknowledgement.INDETERMINATE)

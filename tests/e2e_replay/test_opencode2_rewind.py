# Copyright (c) 2026 Zhambyl Yermagambet
"""Rewind an OpenCode2 session to a native prompt."""

from __future__ import annotations

import json
from typing import TYPE_CHECKING

from domain import ids as domain_ids
from harness.impl.opencode2 import rewind
from harness.models import controls
from harness.models.session import Session
from tests.e2e_replay import opencode2_replay_support as replay_support
from tests.fake_terminal import FakeTerminal
from tests.plugin_tests import support_controls

if TYPE_CHECKING:
    from pathlib import Path

    import pytest

SESSION_ID = "ses_rewindAttachment"
NATIVE_PROMPT = '"Only say Hi. Do not use tools."'
FEED_PROMPT = f"[Attachment: notes.txt]\n{NATIVE_PROMPT}"
# Two short lines that the person typed. Typed text and a short paste keep
# their white space in the native prompt.
INDENTED_PROMPT = "    retries: 3\nExplain this YAML line."


class _Restored:
    """Keep the text that the rewind puts back in the composer."""

    def __init__(self) -> None:
        """Start with no restored text."""
        self.texts: list[str] = []

    def restore(self, _record: object, _request: object, _context: object, text: str) -> None:
        """Keep the restored text."""
        self.texts.append(text)


def _changed_prompt(line: str, changes: dict[str, object]) -> str:
    record = json.loads(line)
    if record["event"]["type"] == "session.inbox.delivered":
        record.update(changes)
    return json.dumps(record)


def _rewind_request(tmp_path: Path, changes: dict[str, object]) -> controls.ApplyRewind:
    """Replay a changed prompt, and ask to rewind to it as the rewind menu does.

    Returns:
        The rewind request with the message ID and the feed text of the prompt.

    """
    fixture = replay_support.fixture_lines("audit_opencode2_greeting.jsonl", SESSION_ID)
    lines = [_changed_prompt(line, changes) for line in fixture]
    entries = json.loads(replay_support.replay(tmp_path, SESSION_ID, lines).entries)["items"]
    messages = [entry["body"] for entry in entries if entry["type"] == "message"]
    body = next(message for message in messages if message["role"] == "user")
    return controls.ApplyRewind(
        session_id=domain_ids.SessionId(SESSION_ID), request_id=domain_ids.RequestId("rewind-one"),
        target_message_id=domain_ids.MessageId(body["message_id"]), target_text=body["content"]["text"],
        newer_prompt_count=0, mode="conversation",
    )


def _rewind(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, request: controls.ApplyRewind,
) -> tuple[controls.RewindResult, list[str]]:
    """Rewind, and keep the text that goes back in the composer.

    Returns:
        The rewind result and the restored texts.

    """
    restored = _Restored()
    monkeypatch.setattr(rewind, "_restore", restored.restore)
    session = Session(
        request.session_id, domain_ids.ActorId(f"{SESSION_ID}:lead"), str(tmp_path / f"{SESSION_ID}.jsonl"),
        str(tmp_path),
    )
    context = support_controls.control_context(session, FakeTerminal().plugin())
    return rewind.ApplyRewindHandler()(request, context), restored.texts


# Harness limit: opencode2 only. The OpenCode2 rewind control finds the native prompt in the native log.
def test_rewind_to_prompt_with_attachment(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Find the prompt by its message ID, and put the native prompt back without the attachment lines.

    The feed shows each attachment as a line before the prompt text, and the
    rewind menu sends that feed text. The space that OpenCode2 adds at the
    end of a pasted prompt does not come back.
    """
    # OpenCode2 keeps a pasted prompt with a space at its end.
    request = _rewind_request(tmp_path, {"attachment_names": ["notes.txt"], "prompt": f"{NATIVE_PROMPT} "})

    result, restored = _rewind(tmp_path, monkeypatch, request)

    assert request.target_text == f"{FEED_PROMPT} "
    assert (result.status, result.restored_text) == (controls.ControlAcknowledgement.ACKNOWLEDGED, NATIVE_PROMPT)
    assert restored == [NATIVE_PROMPT]


# Harness limit: opencode2 only. The OpenCode2 rewind control finds the native prompt in the native log.
def test_rewind_keeps_the_indent_of_a_prompt(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Put back the white space that the person wrote at the start of the prompt."""
    request = _rewind_request(tmp_path, {"prompt": INDENTED_PROMPT})

    result, restored = _rewind(tmp_path, monkeypatch, request)

    assert (result.status, result.restored_text) == (controls.ControlAcknowledgement.ACKNOWLEDGED, INDENTED_PROMPT)
    assert restored == [INDENTED_PROMPT]

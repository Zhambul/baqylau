# Copyright (c) 2026 Zhambyl Yermagambet
"""Rewind an OpenCode2 session to a prompt that has attachments."""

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


class _Restored:
    """Keep the text that the rewind puts back in the composer."""

    def __init__(self) -> None:
        """Start with no restored text."""
        self.texts: list[str] = []

    def restore(self, _record: object, _request: object, _context: object, text: str) -> None:
        """Keep the restored text."""
        self.texts.append(text)


def _with_attachment(line: str) -> str:
    record = json.loads(line)
    if record["event"]["type"] == "session.inbox.delivered":
        record["attachment_names"] = ["notes.txt"]
        # OpenCode2 keeps a pasted prompt with a space at its end.
        record["prompt"] = f"{record['prompt']} "
    return json.dumps(record)


def _rewind_request(tmp_path: Path) -> controls.ApplyRewind:
    """Replay a prompt with an attachment, and ask to rewind to it as the rewind menu does.

    Returns:
        The rewind request with the message ID and the feed text of the prompt.

    """
    fixture = replay_support.fixture_lines("audit_opencode2_greeting.jsonl", SESSION_ID)
    lines = [_with_attachment(line) for line in fixture]
    entries = json.loads(replay_support.replay(tmp_path, SESSION_ID, lines).entries)["items"]
    messages = [entry["body"] for entry in entries if entry["type"] == "message"]
    body = next(message for message in messages if message["role"] == "user")
    return controls.ApplyRewind(
        session_id=domain_ids.SessionId(SESSION_ID), request_id=domain_ids.RequestId("rewind-one"),
        target_message_id=domain_ids.MessageId(body["message_id"]), target_text=body["content"]["text"],
        newer_prompt_count=0, mode="conversation",
    )


# Harness limit: opencode2 only. The OpenCode2 rewind control finds the native prompt in the native log.
def test_rewind_to_prompt_with_attachment(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Find the prompt by its message ID, and put the native prompt back without the attachment lines.

    The feed shows each attachment as a line before the prompt text, and the
    rewind menu sends that feed text. The space that OpenCode2 adds at the
    end of a pasted prompt does not come back.
    """
    request = _rewind_request(tmp_path)
    restored = _Restored()
    monkeypatch.setattr(rewind, "_restore", restored.restore)
    session = Session(
        request.session_id, domain_ids.ActorId(f"{SESSION_ID}:lead"), str(tmp_path / f"{SESSION_ID}.jsonl"),
        str(tmp_path),
    )
    context = support_controls.control_context(session, FakeTerminal().plugin())

    result = rewind.ApplyRewindHandler()(request, context)

    assert request.target_text == f"{FEED_PROMPT} "
    assert (result.status, result.restored_text) == (controls.ControlAcknowledgement.ACKNOWLEDGED, NATIVE_PROMPT)
    assert restored.texts == [NATIVE_PROMPT]

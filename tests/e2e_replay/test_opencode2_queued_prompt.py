# Copyright (c) 2026 Zhambyl Yermagambet
"""Remove a queued OpenCode2 prompt with a file from the dashboard queue when OpenCode2 delivers it."""

from __future__ import annotations

import json
from typing import TYPE_CHECKING

from domain.ids import RequestId, SessionId
from harness.models import controls
from harness.services.control_effects import ControlEffectRecorder
from tests import http_test_assets, http_test_controls
from tests.e2e_replay import opencode2_replay_support as replay_support, opencode2_support

if TYPE_CHECKING:
    from pathlib import Path

    from tests.http_test_pane_models import RunningDaemon
    from tests.provider_graph import ProviderGraph

SESSION_ID = "ses_queuedFile"
DELIVERED = "session.inbox.delivered"
FILE_NAME = "notes.txt"


# Harness limit: opencode2 only. OpenCode2 names each file of a delivered prompt in front of its text.
def test_delivered_file_prompt_leaves_the_queue(tmp_path: Path) -> None:
    """Show the text of a queued prompt with a file, and remove it when OpenCode2 delivers it.

    A send that the native inbox does not take at once is queued. The
    delivered prompt names the file as `[Attachment: notes.txt]` before the
    text, so the queue must keep only the text, and not the local path.
    """
    graph = opencode2_support.application(tmp_path)
    native_log = _NativeLog(tmp_path, graph)
    with http_test_assets.running_server(graph) as server:
        native_log.start(server)
        _queue_with_file(graph, native_log.prompt)
        assert _queued_texts(server) == [native_log.prompt]
        native_log.deliver()
        assert not _queued_texts(server)


class _NativeLog:
    """Write the native log of one session whose prompt has a file."""

    def __init__(self, directory: Path, graph: ProviderGraph) -> None:
        fixture = replay_support.fixture_lines("audit_opencode2_greeting.jsonl", SESSION_ID)
        self.lines = [_with_file(line) for line in fixture]
        self.delivery = [DELIVERED in line for line in self.lines].index(True)
        self.path = directory / f"{SESSION_ID}.jsonl"
        self.graph = graph

    @property
    def prompt(self) -> str:
        """The text of the prompt that OpenCode2 delivers.

        Returns:
            The prompt text without its file.

        """
        return json.loads(self.lines[self.delivery])["prompt"]

    def start(self, server: RunningDaemon) -> None:
        """Write the records before the delivery, and register the session with the last of them."""
        self._write(self.lines[: self.delivery])
        replay_support.register(server, self.lines[self.delivery - 1])
        opencode2_support.drain(self.graph)

    def deliver(self) -> None:
        """Write the delivery of the prompt and the records after it."""
        self._write(self.lines[self.delivery :])
        opencode2_support.drain(self.graph)

    def _write(self, lines: list[str]) -> None:
        with self.path.open("a", encoding="utf-8") as log:
            log.writelines(f"{line}\n" for line in lines)


def _with_file(line: str) -> str:
    record = json.loads(line)
    if record["event"]["type"] == DELIVERED:
        record["attachment_names"] = [FILE_NAME]
    return json.dumps(record)


def _queue_with_file(graph: ProviderGraph, prompt: str) -> None:
    """Record what the send control records when the native inbox does not take the prompt at once."""
    session = graph.sessions.find(SessionId(SESSION_ID))
    assert session is not None
    attachment = controls.AttachmentReference(f"/uploads/abc123/{FILE_NAME}", FILE_NAME, "text/plain")
    session_id = SessionId(SESSION_ID)
    send = controls.SendText(session_id, RequestId("send-with-file"), prompt, attachments=(attachment,))
    graph.provider("control_effects_service", ControlEffectRecorder).message_queued(session, send)
    opencode2_support.drain(graph)


def _queued_texts(server: RunningDaemon) -> list[str]:
    response = http_test_controls.get(server, f"/api/sessions/{SESSION_ID}/application")
    queue = json.loads(response.body.raw)["composer"]["queue"]
    return [] if queue is None else [queued["text"] for queued in queue["items"]]

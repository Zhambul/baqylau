# Copyright (c) 2026 Zhambyl Yermagambet
"""Show a Codex composer and model picker on a fake terminal."""

from __future__ import annotations

import json
import textwrap
from typing import TYPE_CHECKING

from domain.ids import WindowId
from terminal.models import input as input_models
from tests.codex_model_picker_support import FakePicker

if TYPE_CHECKING:
    from pathlib import Path

    from tests.fake_terminal import FakeTerminal

EMPTY_PROMPT = "Ask Codex to do anything"
PICKER_WINDOW = WindowId("window")
WORKING = "\u2022 Working (3s \u2022 esc to interrupt)"
DONE = "\u2022 Done."
COMPOSER_WIDTH = 60
# Codex shows a paste of more characters than this as one placeholder.
LARGE_PASTE_CHARACTERS = 1000


class CodexScreen:
    """Show a Codex composer with a draft, and the model picker after /model."""

    def __init__(self, terminal: FakeTerminal, draft: str, *, working: bool = False) -> None:
        """Take over the input and screen of the fake terminal."""
        self.terminal = terminal
        self.draft = draft
        self.status = WORKING if working else DONE
        self.picker: FakePicker | None = None
        self.chosen: list[str] = []
        self.draft_at_submit: list[str] = []
        self._native = (terminal.submit_text, terminal.insert_text, terminal.send_key)
        terminal.submit_text = self.submit_text  # type: ignore[method-assign]
        terminal.insert_text = self.insert_text  # type: ignore[method-assign]
        terminal.send_key = self.send_key  # type: ignore[method-assign]
        self._paint()

    def submit_text(self, request: input_models.TextSubmitRequest) -> input_models.TextSubmitResponse:
        """Open the picker for /model, or send the message.

        Returns:
            The fake terminal response.

        """
        self.draft_at_submit.append(self.draft)
        response = self._native[0](request)
        if request.text == "/model":
            self.picker = FakePicker()
            self.picker.paste_text(PICKER_WINDOW, request.text)
        else:
            self.draft = ""
        self._paint()
        return response

    def insert_text(self, request: input_models.TextInsertRequest) -> input_models.TextInsertResponse:
        """Paste text into the composer.

        Returns:
            The fake terminal response.

        """
        response = self._native[1](request)
        self.draft += request.text
        self._paint()
        return response

    def send_key(self, request: input_models.KeySendRequest) -> input_models.KeySendResponse:
        """Move in the picker, or clear the composer.

        Returns:
            The fake terminal response.

        """
        response = self._native[2](request)
        if self.picker is not None:
            self._picker_key(self.picker, request.key)
        elif request.key in {"ctrl+u", "ctrl+k"}:
            self.draft = ""
        self._paint()
        return response

    def _picker_key(self, picker: FakePicker, key: str) -> None:
        picker.send_key(PICKER_WINDOW, key)
        if picker.index >= len(picker.steps):
            self.chosen = picker.chosen
            self.picker = None

    def _paint(self) -> None:
        if self.picker is not None:
            self.terminal.screen_text = self.picker.read_text(PICKER_WINDOW)
            return
        composer = self.draft or EMPTY_PROMPT
        self.terminal.screen_text = f"{self.status}\n\n\u203a {composer}\n\n  ? for shortcuts"


def wrapped_composer(draft: str) -> str:
    """Show a draft on composer rows that wrap, as Codex does.

    Returns:
        The screen text.

    """
    rows = textwrap.wrap(draft, COMPOSER_WIDTH) or [EMPTY_PROMPT]
    lines = [f"  {row}" for row in rows]
    lines[0] = f"\u203a {rows[0]}"
    return "\n".join([*lines, "", "  gpt-5.6-sol high"])


def insert_wrapped(terminal: FakeTerminal, request: input_models.TextInsertRequest) -> input_models.TextInsertResponse:
    """Paste text and show it on wrapped composer rows, or as one placeholder when it is large.

    Returns:
        The fake terminal response.

    """
    terminal.inserted.append((request.window_id, request.text, request.mode))
    shown = request.text
    if len(shown) > LARGE_PASTE_CHARACTERS:
        shown = f"[Pasted Content {len(shown)} chars]"
    terminal.screen_text = wrapped_composer(shown)
    return input_models.TextInsertResponse(succeeded=True)


def compact_on_submit(
    terminal: FakeTerminal, rollout: Path, request: input_models.TextSubmitRequest,
) -> input_models.TextSubmitResponse:
    """Take a command and write the compaction event that Codex writes for /compact.

    Returns:
        The fake terminal response.

    """
    terminal.submitted.append((request.window_id, request.text, request.mode))
    event = {"type": "event_msg", "payload": {"type": "context_compacted"}}
    rollout.write_text(f"{json.dumps(event)}\n", encoding="utf-8")
    return input_models.TextSubmitResponse(succeeded=True)

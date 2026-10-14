# Copyright (c) 2026 Zhambyl Yermagambet
"""A wide paint after a narrow period shows the feed that a new wide pane shows.

The pane kept the item count of its last paint at the widest width. Big shell
outputs gave a small count. When short messages came while the pane was
narrow, the narrow paints kept only that old count, and forgot messages that a
wide paint shows. The pane now counts the items that a paint at the widest
width shows of the feed of now.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from tests import client_test_models, test_client_loading

if TYPE_CHECKING:
    import pytest

WIDE = 160
NARROW = 40
SHELL_COUNT = 3
SHELL_LINES = 3000
MESSAGE_COUNT = 3000
SESSION = "session-one"


class _NoSections:
    """Give the pane no extension sections, and ask the daemon nothing."""

    def current(self, _width: int) -> object:
        """Return no sections.

        Returns:
            An empty sections reply.

        """
        return test_client_loading.load_shared("_model_terminal").PaneSectionsReply()


def _shells() -> list[client_test_models.JsonValue]:
    return [entry for index in range(SHELL_COUNT) for entry in _shell(index)]


def _shell(index: int) -> tuple[client_test_models.JsonValue, ...]:
    shell_id = f"shell-{index}"
    started: dict[str, client_test_models.JsonValue] = {
        "shell_id": shell_id, "command": {"text": f"make {index}"}, "execution": "foreground",
    }
    written: dict[str, client_test_models.JsonValue] = {
        "shell_id": shell_id, "stream": "output", "mode": "append", "content": {"text": "output line\n" * SHELL_LINES},
    }
    return (
        client_test_models.lead_pane_entry(str(index * 2 + 1), "shell_started", started),
        client_test_models.lead_pane_entry(str(index * 2 + 2), "shell_output", written),
    )


def _messages() -> list[client_test_models.JsonValue]:
    first = SHELL_COUNT * 2 + 1
    feed: list[client_test_models.JsonValue] = []
    for row in range(first, first + MESSAGE_COUNT):
        message: dict[str, client_test_models.JsonValue] = {
            "role": "assistant", "phase": "end_turn", "content": {"text": f"message {row} in one line"},
        }
        feed.append(client_test_models.lead_pane_entry(str(row), "message", message))
    return feed


def _painted_count(monkeypatch: pytest.MonkeyPatch, pane: object, width: int) -> int:
    monkeypatch.setenv("COLUMNS", str(width))
    pane.paint()  # type: ignore[attr-defined]
    return len(list(pane.model.feed()))  # type: ignore[attr-defined]


def _pane() -> object:
    return test_client_loading.load_shared("terminal_pane").Pane("mirror", SESSION, _NoSections())


def test_wide_paint_after_narrow_period(monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    """The kept feed after a grow is the feed that a new pane at that width keeps."""
    monkeypatch.setattr(test_client_loading.load_shared("_handoff"), "publish", lambda *_arguments: None)
    pane = _pane()
    pane.model.apply_page({"items": _shells()})  # type: ignore[attr-defined]
    _painted_count(monkeypatch, pane, WIDE)
    _painted_count(monkeypatch, pane, NARROW)
    pane.model.apply_frame({"entries": _messages()})  # type: ignore[attr-defined]
    _painted_count(monkeypatch, pane, NARROW)
    again = _painted_count(monkeypatch, pane, WIDE)
    fresh = _pane()
    fresh.model.apply_page({"items": _shells() + _messages()})  # type: ignore[attr-defined]

    expected = _painted_count(monkeypatch, fresh, WIDE)

    capsys.readouterr()
    assert again == expected

# Copyright (c) 2026 Zhambyl Yermagambet
"""A narrow paint does not make the pane forget the feed that a wide paint shows.

A narrow pane shows fewer feed items in its scrollback. The pane forgot each
item that a paint did not show, so after a shrink and a grow the pane showed
less of the session until it connected again.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from tests import client_test_models, test_client_loading

if TYPE_CHECKING:
    import pytest

WIDE = 120
NARROW = 40
SHELL_COUNT = 200
OUTPUT_LINES = 30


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
    output = f"a line of the output of command {index}, with some words\n" * OUTPUT_LINES
    started: dict[str, client_test_models.JsonValue] = {
        "shell_id": shell_id, "command": {"text": f"make test {index}"}, "execution": "foreground",
    }
    written: dict[str, client_test_models.JsonValue] = {
        "shell_id": shell_id, "stream": "output", "mode": "append", "content": {"text": output},
    }
    return (
        client_test_models.lead_pane_entry(str(index * 2 + 1), "shell_started", started),
        client_test_models.lead_pane_entry(str(index * 2 + 2), "shell_output", written),
    )


def _paint(monkeypatch: pytest.MonkeyPatch, pane: object, width: int) -> int:
    monkeypatch.setenv("COLUMNS", str(width))
    pane.paint()  # type: ignore[attr-defined]
    return len(list(pane.model.feed()))  # type: ignore[attr-defined]


def test_narrow_paint_keeps_the_wide_feed(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str],
) -> None:
    """A shrink and then a grow show the same feed as before the shrink."""
    monkeypatch.setattr(test_client_loading.load_shared("_handoff"), "publish", lambda *_arguments: None)
    pane = test_client_loading.load_shared("terminal_pane").Pane("mirror", "session-one", _NoSections())
    pane.model.apply_page({"items": _shells()})

    wide = _paint(monkeypatch, pane, WIDE)
    _paint(monkeypatch, pane, NARROW)
    again = _paint(monkeypatch, pane, WIDE)

    capsys.readouterr()
    assert wide < SHELL_COUNT
    assert again == wide


def test_narrow_frame_keeps_the_wide_feed(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str],
) -> None:
    """A frame that a narrow pane paints does not make the pane forget the wide feed."""
    monkeypatch.setattr(test_client_loading.load_shared("_handoff"), "publish", lambda *_arguments: None)
    pane = test_client_loading.load_shared("terminal_pane").Pane("mirror", "session-one", _NoSections())
    shells = _shells()
    pane.model.apply_page({"items": shells[:-2]})

    wide = _paint(monkeypatch, pane, WIDE)
    _paint(monkeypatch, pane, NARROW)
    pane.model.apply_frame({"entries": shells[-2:]})
    _paint(monkeypatch, pane, NARROW)
    again = _paint(monkeypatch, pane, WIDE)

    capsys.readouterr()
    assert again >= wide - 1

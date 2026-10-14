# Copyright (c) 2026 Zhambyl Yermagambet
"""A pane that expands a long file and collapses it again shows the same feed as before.

A pane keeps only the feed that its paint shows. An expanded file fills the
scrollback, so that paint shows few items. The pane must keep the items that
a paint with no expanded item shows, or it forgets the older feed.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from tests import client_test_models, test_client_loading

if TYPE_CHECKING:
    import types

    import pytest

WIDTH = 80
MESSAGE_LINES = 40
# The newest row of the feed: the file comes after every message.
FILE_ID = "100000"


class _NoSections:
    def current(self, _width: int) -> object:
        return test_client_loading.load_shared("_model_terminal").PaneSectionsReply()


def _feed() -> list[client_test_models.JsonValue]:
    scrollback = test_client_loading.load_shared("_render_styles").SCROLLBACK_ROWS
    message_count = scrollback // MESSAGE_LINES * 2
    feed: list[client_test_models.JsonValue] = [
        client_test_models.lead_pane_entry(str(row), "message", {
            "role": "assistant", "phase": "end_turn", "content": {"text": f"message {row}\n" * MESSAGE_LINES},
        })
        for row in range(1, message_count)
    ]
    lines = "".join(f"line {number}\n" for number in range(scrollback))
    feed.append(client_test_models.lead_pane_entry(FILE_ID, "file", {
        "path": "big.py", "action": "read", "content": {"text": lines},
    }))
    return feed


def _painted_count(monkeypatch: pytest.MonkeyPatch, pane: types.SimpleNamespace, opened: frozenset[str]) -> int:
    monkeypatch.setenv("COLUMNS", str(WIDTH))
    pane._opened = opened  # noqa: SLF001 -- Set what the click handoff expanded.
    pane.paint()
    return len(list(pane.model.feed()))


def test_collapse_shows_the_feed_again(monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    """The count of kept items after the collapse is the count before the expansion."""
    monkeypatch.setattr(test_client_loading.load_shared("_handoff"), "publish", lambda *_arguments: None)
    pane = test_client_loading.load_shared("terminal_pane").Pane("mirror", "session-one", _NoSections())
    pane.model.apply_page({"items": _feed()})

    before = _painted_count(monkeypatch, pane, frozenset())
    _painted_count(monkeypatch, pane, frozenset((FILE_ID,)))
    collapsed = _painted_count(monkeypatch, pane, frozenset())

    capsys.readouterr()
    assert collapsed == before

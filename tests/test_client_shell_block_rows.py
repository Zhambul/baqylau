# Copyright (c) 2026 Zhambyl Yermagambet
"""A paint uses the rows of a command block again while the block shows the same values.

A busy mirror painted each command block of its feed again at each frame, and
that was most of its CPU (about 4% of a core for 10 frames each second). A
block that changed, a new width, or a command that stopped must paint new rows.
"""

from __future__ import annotations

import re
from typing import TYPE_CHECKING

from tests import client_test_models, test_client_loading

if TYPE_CHECKING:
    import pytest

WIDTH = 80
NARROW = 60
SHELL_ID = "sh-1"
SHELL_ID_FIELD = "shell_id"
TEXT = "text"
ANSI = re.compile(r"\x1b\[[0-9;]*m|\x1b\]8;[^\x1b]*\x1b\\\\")


class _Painter:
    """Paint one mirror model, and count the command blocks that were painted again."""

    def __init__(self, monkeypatch: pytest.MonkeyPatch) -> None:
        shells = test_client_loading.load_shared("_render_shells")
        self.blocks = 0
        self._painted_rows = shells._painted_rows  # noqa: SLF001 -- Count each new paint of a block.
        monkeypatch.setattr(shells, "_painted_rows", self.counted)
        self.model = test_client_loading.load_shared("_model").SessionModel()
        self.model.apply_page({"items": [
            client_test_models.lead_pane_entry("1", "shell_started", {
                SHELL_ID_FIELD: SHELL_ID, "command": {TEXT: "make"}, "execution": "foreground",
            }),
            client_test_models.lead_pane_entry("2", "shell_finished", {SHELL_ID_FIELD: SHELL_ID, "state": "succeeded"}),
        ]})

    def counted(self, paint: object) -> list[str]:
        """Count one new paint of a block.

        Returns:
            The rows of the block.

        """
        self.blocks += 1
        return self._painted_rows(paint)

    def text(self, width: int = WIDTH) -> str:
        """Paint the mirror.

        Returns:
            The text of the paint, without styles.

        """
        rows = test_client_loading.load_shared("_render").mirror_rows(self.model, width).rows
        return ANSI.sub("", "\n".join(rows))


def test_same_block_paints_once(monkeypatch: pytest.MonkeyPatch) -> None:
    """Three paints of a block that does not change paint its rows once, and show the same text."""
    painter = _Painter(monkeypatch)

    texts = {painter.text() for _ in range(3)}

    assert painter.blocks == 1
    assert len(texts) == 1


def test_changed_block_paints_again(monkeypatch: pytest.MonkeyPatch) -> None:
    """New output, a new width, and a command that runs again in the background each paint new rows."""
    painter = _Painter(monkeypatch)
    assert "■ finished" in painter.text()

    painter.model.apply_frame({"entries": [client_test_models.lead_pane_entry("3", "shell_output", {
        SHELL_ID_FIELD: SHELL_ID, "stream": "output", "mode": "append", "content": {TEXT: "445 passed\n"},
    })]})
    assert "445 passed" in painter.text()
    assert "445 passed" in painter.text(NARROW)

    running = {"running_shell_ids": [SHELL_ID]}
    painter.model.apply_frame({"actors": [{"actor_id": "lead", "background": running}]})
    assert "■ finished" not in painter.text()
    assert painter.blocks == 4  # noqa: PLR2004 -- The first paint, and one for each change.

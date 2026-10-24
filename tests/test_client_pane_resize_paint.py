# Copyright (c) 2026 Zhambyl Yermagambet
"""A resize signal that comes while the pane paints is not lost.

A paint read the width, built the picture, and then cleared the resize flag.
A resize signal during the build only set that flag, so the end of the paint
cleared it, and the pane stayed at the old width until the next frame.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from tests import test_client_loading

if TYPE_CHECKING:
    from collections.abc import Callable

    import pytest

OLD_WIDTH = 120
NEW_WIDTH = 60


class _NoSections:
    """Give the pane no extension sections, and ask the daemon nothing."""

    def current(self, _width: int) -> object:
        """Return no sections.

        Returns:
            An empty sections reply.

        """
        return test_client_loading.load_shared("_model_terminal").PaneSectionsReply()


class _ResizeDuringBuild:
    """Build the picture of a pane, and send a resize signal during the first build."""

    def __init__(self, pane: object, build: Callable[[], object], monkeypatch: pytest.MonkeyPatch) -> None:
        """Keep the pane and its real picture build."""
        self.pane = pane
        self.build = build
        self.monkeypatch = monkeypatch
        self.widths: list[int] = []

    def __call__(self) -> object:
        """Record the width of each build.

        Returns:
            The real picture.

        """
        if not self.widths:
            # The user drags the split: the window gets narrow, and kitty sends
            # SIGWINCH while this paint builds its picture.
            self.monkeypatch.setenv("COLUMNS", str(NEW_WIDTH))
            self.pane.resized()  # type: ignore[attr-defined]
        self.widths.append(self.pane.width)  # type: ignore[attr-defined]
        return self.build()


def test_resize_during_a_paint_is_painted(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str],
) -> None:
    """Paint again at the new width when the width changes during a paint."""
    monkeypatch.setattr(test_client_loading.load_shared("_handoff"), "publish", lambda *_arguments: None)
    pane = test_client_loading.load_shared("_pane").Pane("session-one", lambda _kind: _NoSections())
    monkeypatch.setenv("COLUMNS", str(OLD_WIDTH))
    build = _ResizeDuringBuild(pane, pane._mirror_picture, monkeypatch)  # noqa: SLF001 -- The signal comes during the build.
    monkeypatch.setattr(pane, "_mirror_picture", build)

    pane.paint()

    capsys.readouterr()
    assert build.widths == [OLD_WIDTH, NEW_WIDTH]

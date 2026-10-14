# Copyright (c) 2026 Zhambyl Yermagambet
"""Check a Codex title that Codex writes while the title source reads."""

from __future__ import annotations

from typing import TYPE_CHECKING

from domain import event_session, work_state
from harness.impl.codex.canonical import title as codex_title
from tests.plugin_tests.source_title_support import CodexTitleFixture, codex_title_fixture

if TYPE_CHECKING:
    from pathlib import Path

    import pytest

READ_TITLE = "harness.impl.codex.canonical.sources.native_title.titles.read_title"
CHOSEN = codex_title.CodexNativeTitle("Chosen title", work_state.TitleOrigin.AUTOMATIC)


class _CodexWritesDuringRead:
    """Return the old title, and write the chosen title as Codex does at that time."""

    def __init__(self, title_fixture: CodexTitleFixture) -> None:
        self._fixture = title_fixture
        self._old = title_fixture.titles[0]

    def __call__(self, _path: str) -> codex_title.CodexNativeTitle:
        self._fixture.titles[0] = CHOSEN
        self._fixture.marker[0] += 1
        return self._old


def test_codex_title_written_while_read(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """Report a title that Codex writes while the source reads the old title.

    The write wakes the engine, and the next read must not take the store as
    unchanged.
    """
    title_fixture = codex_title_fixture(monkeypatch, tmp_path)
    monkeypatch.setattr(READ_TITLE, _CodexWritesDuringRead(title_fixture))
    initial = title_fixture.read(None)
    monkeypatch.setattr(READ_TITLE, lambda _path: title_fixture.titles[0])

    assert title_fixture.read(initial.raw_event.source_position).payload == event_session.SessionTitleChanged(
        CHOSEN.text,
        CHOSEN.origin,
    )

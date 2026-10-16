# Copyright (c) 2026 Zhambyl Yermagambet
"""Check that a page of facts commits in one transaction before its side effects run."""

from __future__ import annotations

from dataclasses import replace
from typing import TYPE_CHECKING, cast
from unittest.mock import Mock

import pytest

from domain import event_base, event_session, ids, session_state, work_state
from engine.react import loop as reaction_loop, loop_runtime
from naming.renamer import SessionRenamer
from terminal import adapter as terminal_adapter
from tests import (
    canonical_sessiondata_fixtures as session_fixtures,
    canonical_sessiondata_loop_models as loop_models,
    canonical_sessiondata_loop_support as loop_support,
)

if TYPE_CHECKING:
    from pathlib import Path

    from repository.impl.sqlite.session_data import SqliteSessionDataRepository

CUSTOM_TITLE = "Release the payment fix"
AUTOMATIC_TITLE = "Fix the payment service"
TITLED_SESSION = (
    *session_fixtures.alive(),
    event_session.SessionTitleChanged(CUSTOM_TITLE, work_state.TitleOrigin.CUSTOM),
    event_session.SessionTitleChanged(AUTOMATIC_TITLE, work_state.TitleOrigin.AUTOMATIC),
)
# One page: an automatic title, the custom name, then the automatic title again.
RETITLED_SESSION = (
    *session_fixtures.alive(),
    event_session.SessionTitleChanged(AUTOMATIC_TITLE, work_state.TitleOrigin.AUTOMATIC),
    event_session.SessionTitleChanged(CUSTOM_TITLE, work_state.TitleOrigin.CUSTOM),
    event_session.SessionTitleChanged(AUTOMATIC_TITLE, work_state.TitleOrigin.AUTOMATIC),
)
FACT_CURSORS = (1, 2, 3, 4)
PAGE_FACTS = len(FACT_CURSORS)
TAB_WINDOW = ids.WindowId("7")
SHORT_PAGE = 3
PAGE_READS = ((loop_runtime.REACTION_BATCH_SIZE, 1), (SHORT_PAGE, 2))


class _LateReadModel:
    """Read the read model of the loop, which exists only after the loop."""

    def __init__(self) -> None:
        self.read_model: SqliteSessionDataRepository | None = None

    def loop_over(
        self, tmp_path: Path, reaction: _ReadingReaction,
    ) -> tuple[reaction_loop.ReactionLoop, loop_models.RecordingAudit]:
        loop, read_model, audit = loop_support.loop_over(tmp_path, TITLED_SESSION, reaction=reaction)
        self.read_model = read_model
        return loop, audit

    def read(self, session_id: ids.SessionId) -> session_state.SessionData | None:
        assert self.read_model is not None
        return self.read_model.read(session_id)

    def progress(self) -> int:
        assert self.read_model is not None
        return self.read_model.progress()


class _ReadingReaction:
    """Record for each fact whether the read model has that fact when its reaction runs."""

    def __init__(self, late_read_model: _LateReadModel) -> None:
        self.late_read_model = late_read_model
        self.cursors: list[int] = []
        self.saw_own_fact: list[bool] = []

    def react(self, canonical_event: event_base.CanonicalEvent[event_base.EventPayload]) -> None:
        cursor = canonical_event.cursor or 0
        stored = self.late_read_model.read(canonical_event.session_id)
        progress = self.late_read_model.progress()
        self.cursors.append(cursor)
        self.saw_own_fact.append(stored is not None and progress >= cursor)


class _RecordingTerminal:
    """Show every session in one tab and record each tab title."""

    def __init__(self) -> None:
        self.titles: list[str] = []

    def shown_window(self, _session_id: ids.SessionId) -> ids.WindowId | None:
        return TAB_WINDOW

    def rename_session_tab(
        self, _session_id: ids.SessionId, title: str,
    ) -> terminal_adapter.SessionTerminalResult:
        self.titles.append(title)
        return terminal_adapter.SessionTerminalResult(succeeded=True)


def test_page_commits_in_one_transaction(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Write all facts of a page and the progress mark in one write, each row with its own fact cursor."""
    loop, read_model, _audit = loop_support.loop_over(tmp_path, TITLED_SESSION)
    apply_page = Mock(wraps=read_model.apply_page)
    monkeypatch.setattr(read_model, "apply_page", apply_page)

    assert loop.tick() == PAGE_FACTS

    apply_page.assert_called_once()
    call = apply_page.call_args
    assert tuple(fact.canonical_cursor for fact in call.args[0]) == FACT_CURSORS
    assert call.args[1] == read_model.progress()
    assert session_fixtures.required_data(read_model).session.title == CUSTOM_TITLE


def test_reaction_sees_the_state_of_its_fact(tmp_path: Path) -> None:
    """Run each reaction after the page commit, so that the read model has its fact."""
    late_read_model = _LateReadModel()
    reaction = _ReadingReaction(late_read_model)
    loop, _audit = late_read_model.loop_over(tmp_path, reaction)

    loop.tick()

    assert tuple(reaction.cursors) == FACT_CURSORS
    assert all(reaction.saw_own_fact)


def test_renamer_gets_the_title_of_each_fact(tmp_path: Path) -> None:
    """Rename the tab for each new title of one page, and keep the custom title over a later automatic one."""
    terminal = _RecordingTerminal()
    loop, _read_model, audit = loop_support.loop_over(tmp_path, RETITLED_SESSION)
    renamer = SessionRenamer(cast("terminal_adapter.TerminalAdapter", terminal))
    loop.dependencies = replace(loop.dependencies, session_listeners=(renamer,))

    assert loop.tick() == len(RETITLED_SESSION)

    assert terminal.titles == [AUTOMATIC_TITLE, CUSTOM_TITLE]
    assert not audit.failures


@pytest.mark.parametrize(("page_size", "page_reads"), PAGE_READS)
def test_drain_reads_until_the_head(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, page_size: int, page_reads: int,
) -> None:
    """Read no empty page after the page that ends at the head, and read on after a page that ends before it."""
    loop, read_model, _audit = loop_support.loop_over(tmp_path, TITLED_SESSION)
    monkeypatch.setattr(loop_runtime, "REACTION_BATCH_SIZE", page_size)
    reader = loop.dependencies.canonical_fact_reader
    read_page = Mock(wraps=reader.current_fact_page)
    monkeypatch.setattr(reader, "current_fact_page", read_page)

    assert loop.drain(bool) == PAGE_FACTS

    assert read_page.call_count == page_reads
    assert read_model.progress() == PAGE_FACTS

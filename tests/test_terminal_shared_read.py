# Copyright (c) 2026 Zhambyl Yermagambet
"""The notifier scan and the tab paint use a recent terminal read; the engine sample is always a new read.

In a busy daemon each notifier scan and each tab paint read all kitty windows
again, more than one read each second. Each read is a full window list that
kitty must make (about 3 ms of kitty CPU). Liveness confirms a changed window
owner only with a second, new terminal read, so the engine sample may not use
an old read.
"""

from __future__ import annotations

from types import SimpleNamespace
from typing import TYPE_CHECKING, cast

from domain.actor_state import ActorStatus
from engine.interpret.snapshots import TERMINAL_SNAPSHOT_INTERVAL_SECONDS
from terminal import adapter as terminal_adapter, theme, window_reads
from terminal.models import metadata, tab_results, values
from tests.fake_terminal import FakeSessions, window
from tests.plugin_tests import terminal_plugin_values, vocabulary as fixture

if TYPE_CHECKING:
    from terminal.contract import TerminalPlugin
    from terminal.models.tabs import TabColorClearRequest, TabColorSetRequest

KITTY_WINDOW = 7
TWO = 2
SESSION = terminal_plugin_values.PRIMARY_SESSION
WORKING = theme.tab_appearance(ActorStatus.WORKING)
SHARED_READ_SECONDS = window_reads.SHARED_READ_SECONDS


class _Kitty:
    """Give one window, tagged for the session or not; count each window read, and keep each tab paint."""

    def __init__(self, *, tagged: bool) -> None:
        self.tagged = tagged
        self.reads = 0
        self.painted: list[TabColorSetRequest] = []
        self.now = 100.0
        self._last: tuple[values.WindowInfo, ...] = ()

    def windows(self) -> tuple[values.WindowInfo, ...]:
        self.reads += 1
        tags = {values.SESSION_WINDOW_TAG: fixture.SESSION_ONE_ID} if self.tagged else {}
        self._last = (window(KITTY_WINDOW, tags=tags),)
        return self._last

    def last_windows(self) -> tuple[values.WindowInfo, ...]:
        return self._last

    def with_descendants(self, windows: tuple[values.WindowInfo, ...]) -> tuple[values.WindowInfo, ...]:
        return windows

    def tag_window(self, request: metadata.WindowTagRequest) -> metadata.WindowTagResponse:
        self.tagged = bool(request.tags.get(values.SESSION_WINDOW_TAG))
        return metadata.WindowTagResponse(succeeded=True)

    def set_tab_color(self, request: TabColorSetRequest) -> tab_results.TabColorSetResponse:
        self.painted.append(request)
        return tab_results.TabColorSetResponse(succeeded=True)

    def clear_tab_color(self, _request: TabColorClearRequest) -> tab_results.TabColorClearResponse:
        return tab_results.TabColorClearResponse(succeeded=True)


def _adapter(kitty: _Kitty) -> terminal_adapter.TerminalAdapter:
    plugin = SimpleNamespace(metadata=kitty, tabs=kitty)
    sessions = FakeSessions({fixture.SESSION_ONE_ID: str(KITTY_WINDOW)})
    return terminal_adapter.TerminalAdapter(cast("TerminalPlugin", plugin), sessions, lambda: kitty.now)


def test_notifier_scan_uses_a_recent_read() -> None:
    """A scan just after the engine read asks kitty nothing; a later scan reads again."""
    kitty = _Kitty(tagged=True)
    adapter = _adapter(kitty)
    adapter.windows()

    kitty.now += SHARED_READ_SECONDS / 2
    assert adapter.live_sessions() == frozenset((SESSION,))
    assert kitty.reads == 1

    kitty.now += SHARED_READ_SECONDS
    assert adapter.live_sessions() == frozenset((SESSION,))
    assert kitty.reads == TWO


def test_engine_sample_is_always_a_new_read() -> None:
    """The engine reads kitty again also just after a notifier scan read it."""
    assert SHARED_READ_SECONDS < TERMINAL_SNAPSHOT_INTERVAL_SECONDS
    kitty = _Kitty(tagged=True)
    adapter = _adapter(kitty)
    adapter.live_sessions()

    kitty.now += SHARED_READ_SECONDS / 2
    adapter.windows()

    assert kitty.reads == TWO


def test_paint_reads_again_for_a_new_window() -> None:
    """A window that got its tag after the recent read is painted; the next paint uses that new read."""
    kitty = _Kitty(tagged=False)
    adapter = _adapter(kitty)
    assert adapter.live_sessions() == frozenset()
    kitty.tagged = True

    assert adapter.paint_session_tab(SESSION, WORKING).succeeded
    assert adapter.paint_session_tab(SESSION, theme.tab_appearance(ActorStatus.EXECUTING)).succeeded

    assert kitty.reads == TWO
    assert len(kitty.painted) == TWO


def test_paint_fails_without_a_window() -> None:
    """A session whose window has no tag gets no paint, also after a new read."""
    kitty = _Kitty(tagged=False)

    assert not _adapter(kitty).paint_session_tab(SESSION, WORKING).succeeded
    assert not kitty.painted


def test_tag_write_ends_the_shared_read() -> None:
    """A pane close clears the session tag, and a paint just after it reads kitty again and fails."""
    kitty = _Kitty(tagged=True)
    adapter = _adapter(kitty)
    assert adapter.live_sessions() == frozenset((SESSION,))

    assert adapter.close_session_panes(SESSION).succeeded

    assert not adapter.paint_session_tab(SESSION, WORKING).succeeded
    assert not kitty.painted

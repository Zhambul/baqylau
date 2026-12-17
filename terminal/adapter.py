# Copyright (c) 2026 Zhambyl Yermagambet
"""The session-level terminal service — sessions in, window ids out.

`terminal/contract.py` is keyed on window ids and knows nothing about sessions.
This is where the two meet: every gesture the rest of the system wants is
phrased about a SESSION ("open that session's panes", "paint its tab"), and
resolving one to a window is a RAW EVENT lookup, not an interrogation — the
session row already carries the window its own hook delivery observed, kept
current through every later fact. The terminal is asked only whether that
window is still on screen, because a row can outlive its window.

The session store arrives as a constructor dependency rather than an import:
`terminal/` sits below `app/`, and importing the application graph from here
would close a cycle.
"""

from __future__ import annotations

import time
from typing import TYPE_CHECKING

from domain.errors import UnsupportedRequestError
from domain.ids import SessionId, WindowId
from harness.contract import SessionTerminalState
from terminal import ownership, pane_client, window_reads
from terminal.adapter_models import (
    MAXIMUM_PANE_WIDTH_PERCENT,
    MINIMUM_PANE_WIDTH_PERCENT,
    PERCENT_SCALE,
    SessionFinder as SessionFinder,
    SessionPaneRequest as SessionPaneRequest,
    SessionTerminalResult as SessionTerminalResult,
    TerminalOutcome as TerminalOutcome,
    combined_outcomes,
)
from terminal.models import (
    metadata as metadata_models,
    pane_results,
    panes as pane_models,
    tabs as tab_models,
    values as terminal_values,
)

# The terminal's own window id (`terminal/models/`), distinct from the domain
# fact of the same name: `terminal/` may depend on nothing outside itself, so
# this module — the one place a session's RAW EVENT (`WindowId` above) meets a
# live terminal window — converts explicitly at the boundary rather than
# reusing one NewType across it.

if TYPE_CHECKING:
    from collections.abc import Callable, Iterable, Mapping

    from terminal.contract import TerminalPlugin

# The scoreboard is a fixed five rows — the surface is five lines of session
# statistics, so any other height is either clipped or padded with blank rows.
SCOREBOARD_HEIGHT = 5
SCOREBOARD_SIZE_PERCENT = 5
# A resize is asynchronous: the terminal accepts it, then reports the new size
# on a later read. Ask again after a beat rather than trusting the first
# acknowledgement, and give up after a few rounds instead of spinning.
SCOREBOARD_RESIZE_ATTEMPTS = 3
SCOREBOARD_RESIZE_SETTLE_SECONDS = 0.08

MIRROR_PANE_TITLE = "◧ cmd mirror"
SCOREBOARD_PANE_TITLE = "▪ session"
PANE_CLIENT = pane_client.PANE_CLIENT
SCOREBOARD_CLIENT = pane_client.SCOREBOARD_CLIENT


class _TerminalAdapterState:
    """Store services and shared terminal lookup helpers, and answer display reads.

    A display read uses the last terminal read and asks the terminal nothing,
    so it does not wait on a busy terminal. The engine reads the terminal again
    on each source pass, and an action on a window reads it again. The notifier
    scan and the tab paint use a recent read (`terminal.window_reads`).
    """

    def __init__(
        self,
        terminal_plugin: TerminalPlugin,
        session_finder: SessionFinder,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        """Initialize the object."""
        self._plugin = terminal_plugin
        self._sessions = session_finder
        self._reads = window_reads.WindowReads(terminal_plugin.metadata, clock)

    def shown_window(self, session_id: SessionId) -> WindowId | None:
        """Return the session's window as the last terminal read saw it.

        Returns:
            The window, or None when the last read did not show it.

        """
        return self._live_window(session_id, self._plugin.metadata.last_windows())

    def shown_sessions(self, session_ids: Iterable[SessionId]) -> Mapping[SessionId, WindowId]:
        """Return the sessions whose window the last terminal read showed.

        Returns:
            The verified window of each session on screen.

        """
        return self._windows_on_screen(session_ids, self._plugin.metadata.last_windows())

    def _windows_on_screen(
        self,
        session_ids: Iterable[SessionId],
        windows: tuple[terminal_values.WindowInfo, ...],
    ) -> Mapping[SessionId, WindowId]:
        # Only a tagged window can belong to a session. Check the stored
        # window id only for these owners, even if the list has years of history.
        owners = {window.tags.get(terminal_values.SESSION_WINDOW_TAG) for window in windows}
        on_screen: dict[SessionId, WindowId] = {}
        for session_id in session_ids:
            if session_id in owners:
                window_id = self._live_window(session_id, windows)
                if window_id is not None:
                    on_screen[session_id] = window_id
        return on_screen

    def _live_window(
        self,
        session_id: SessionId,
        windows: tuple[terminal_values.WindowInfo, ...],
    ) -> WindowId | None:
        session = self._sessions.find(session_id)
        window_id = None if session is None else session.terminal_window_id
        if not window_id:
            return None
        native_window_id = terminal_values.WindowId(str(window_id))
        shown = next((window for window in windows if window.window_id == native_window_id), None)
        owner = None if shown is None else shown.tags.get(terminal_values.SESSION_WINDOW_TAG)
        return window_id if owner == str(session_id) else None

    def _tagged(self, tag: str, session_id: SessionId) -> terminal_values.WindowInfo | None:
        for window in self._reads.new():
            if window.tags.get(tag) == str(session_id):
                return window
        return None

    def _tab_windows(self, window_id: terminal_values.WindowId | None) -> tuple[terminal_values.WindowInfo, ...]:
        windows = self._reads.new()
        named = window_id or self._plugin.metadata.current_window_id()
        if named:
            tab_id = next((window.tab_id for window in windows if window.window_id == named), None)
            if tab_id is not None:
                return tuple(window for window in windows if window.tab_id == tab_id)
        focused = tuple(window for window in windows if window.tab_is_focused)
        if focused:
            return focused
        active_tabs = {window.tab_id for window in windows if window.tab_is_active}
        if len(active_tabs) == 1:
            return tuple(window for window in windows if window.tab_is_active)
        return ()


class _TerminalSessionWindows(_TerminalAdapterState, SessionTerminalState):
    """Resolve sessions and their live terminal windows."""

    def window_for_session(self, session_id: SessionId) -> WindowId | None:
        """Return the window for session.

        The session's window, when it is still on screen.

        Returns:
            Window for session.

        """
        session = self._sessions.find(session_id)
        window_id = None if session is None else session.terminal_window_id
        if not window_id:
            return None
        return (
            window_id
            if self.window_is_live(
                session_id,
                window_id,
                self._reads.new(),
            )
            else None
        )

    def window_is_live(
        self,
        session_id: SessionId,
        window_id: WindowId,
        windows: tuple[terminal_values.WindowInfo, ...],
    ) -> bool:
        """Return the window is live.

        Returns:
            Window is live.

        """
        native = terminal_values.WindowId(str(window_id))
        window = next((window_info for window_info in windows if window_info.window_id == native), None)
        if window is None:
            return False
        owner = window.tags.get(terminal_values.SESSION_WINDOW_TAG)
        return owner == str(session_id)

    def window_hosts_process(
        self,
        window_id: WindowId,
        process_id: int | None,
        process_name: str,
    ) -> bool:
        """Whether the named harness is the foreground process in this window.

        A terminal window id is inherited by every child command. It is a location
        hint, not ownership proof. A hook's resolved CLI PID is exact. A
        resume-launch observation can arrive before its hook and has no PID,
        so that one case uses the plugin's exact executable name.

        Returns:
            Whether the named harness is the foreground process in this window.

        """
        native = terminal_values.WindowId(str(window_id))
        window = next(
            (window_info for window_info in self._reads.new() if window_info.window_id == native),
            None,
        )
        if window is None:
            return False
        # The process table is read only when the terminal's own report does not
        # name the process: the process can be a child of the window's program.
        return ownership.window_hosts_process(window, process_id, process_name) or ownership.window_hosts_process(
            self._plugin.metadata.with_descendants((window,))[0],
            process_id,
            process_name,
        )

    def live_sessions(self) -> frozenset[SessionId]:
        """Return every session whose window is still on screen.

        This is `window_for_session` for all sessions, with ONE window listing
        instead of one for each session. Listing the windows costs a subprocess
        in the real plugins. The session tag of each window names a candidate,
        so the read looks up only the sessions that have a window, and not each
        stored session. The notifier calls it at each scan, so it uses a recent
        read (`terminal.window_reads`).

        Returns:
            Live sessions.

        """
        windows = self._reads.recent()
        owners = {window.tags.get(terminal_values.SESSION_WINDOW_TAG) for window in windows}
        return frozenset(self._windows_on_screen((SessionId(owner) for owner in owners if owner), windows))

    def current_window(self) -> WindowId | None:
        """Return the current window.

        Returns:
            Current window.

        """
        native = self._plugin.metadata.current_window_id()
        return WindowId(str(native)) if native else None

    def windows(self) -> tuple[terminal_values.WindowInfo, ...]:
        """Return the terminal windows for harness session discovery.

        Discovery asks which window hosts a harness process, so each window also
        lists the processes below the ones that the terminal reports. This is
        always a new read: liveness confirms a changed owner only with a second,
        new read of the terminal.

        Returns:
            Terminal windows for harness session discovery.

        """
        return self._plugin.metadata.with_descendants(self._reads.new())

    def session_for_window(self, window_id: WindowId | None) -> SessionId | None:
        """Return the session for window.

        Returns:
            Session for window.

        """
        native = terminal_values.WindowId(str(window_id)) if window_id else None
        for window in self._tab_windows(native):
            session_id = window.tags.get(terminal_values.SESSION_WINDOW_TAG)
            if session_id:
                return SessionId(session_id)
        return None


class _TerminalPaneDiscovery(_TerminalSessionWindows):
    """Discover the sessions on screen and maintain session panes."""

    def sessions_on_screen_now(self, session_ids: Iterable[SessionId]) -> frozenset[SessionId]:
        """Return the sessions whose window one new terminal read shows.

        A read that a person asks for, such as the resume list, must not show
        a session as active after its window closed. The last read of the engine
        can be older than one second when the computer is busy.

        Returns:
            The sessions on screen.

        """
        return frozenset(self._windows_on_screen(session_ids, self._reads.new()))

    def session_panes_are_open(self, session_id: SessionId) -> bool:
        """Check the panes in the tab of the recorded session window.

        Returns:
            True if the tab contains both panes.

        """
        session = self._sessions.find(session_id)
        if session is None or session.terminal_window_id is None:
            return False
        return self._confirm_panes_alive(session_id, session.terminal_window_id).succeeded

    def _confirm_panes_alive(self, session_id: SessionId, anchor_window_id: WindowId) -> SessionTerminalResult:
        windows = self._reads.new()
        host = next((window for window in windows if window.window_id == str(anchor_window_id)), None)
        if host is None:
            return SessionTerminalResult(succeeded=False, reason="session window is missing")
        for tag, pane_name in (
            (terminal_values.ACTIVITY_PANE_TAG, "mirror"),
            (terminal_values.SCOREBOARD_PANE_TAG, "scoreboard"),
        ):
            panes = [window for window in windows if window.tags.get(tag) == str(session_id)]
            if not panes:
                return SessionTerminalResult(succeeded=False, reason=f"{pane_name} pane process exited on startup")
            if len(panes) != 1 or panes[0].tab_id != host.tab_id:
                return SessionTerminalResult(succeeded=False, reason=f"{pane_name} pane has a duplicate or wrong tab")
        return SessionTerminalResult(succeeded=True)

    def _close_session_panes(
        self,
        session_id: SessionId,
        *,
        clear_tab: bool,
    ) -> SessionTerminalResult:
        outcomes = self._close_owned_panes(session_id)
        session_window_id = self.window_for_session(session_id)
        if clear_tab and session_window_id is not None:
            native_session_window_id = terminal_values.WindowId(str(session_window_id))
            cleared_tags = {terminal_values.SESSION_WINDOW_TAG: ""}
            outcomes.extend(
                (
                    self._plugin.tabs.clear_tab_color(tab_models.TabColorClearRequest(native_session_window_id)),
                    self._reads.tag_window(metadata_models.WindowTagRequest(native_session_window_id, cleared_tags)),
                ),
            )
        return combined_outcomes(outcomes, "terminal pane close failed")

    def _close_owned_panes(self, session_id: SessionId) -> list[TerminalOutcome]:
        windows = self._reads.new()
        return [
            self._plugin.panes.close_pane(pane_models.PaneCloseRequest(window.window_id))
            for tag in (terminal_values.SCOREBOARD_PANE_TAG, terminal_values.ACTIVITY_PANE_TAG)
            for window in windows
            if window.tags.get(tag) == str(session_id)
        ]

    def _settle_scoreboard_height(self, session_id: SessionId) -> SessionTerminalResult:
        for _ in range(SCOREBOARD_RESIZE_ATTEMPTS):
            scoreboard = self._tagged(terminal_values.SCOREBOARD_PANE_TAG, session_id)
            if scoreboard is None:
                return SessionTerminalResult(succeeded=False, reason="scoreboard pane is not open")
            row_difference = SCOREBOARD_HEIGHT - scoreboard.lines
            if row_difference == 0:
                return SessionTerminalResult(succeeded=True)
            response = self._plugin.panes.resize_pane(
                pane_models.PaneResizeRequest(scoreboard.window_id, pane_models.SplitAxis.VERTICAL, row_difference),
            )
            if not response.succeeded:
                return SessionTerminalResult(succeeded=False, reason=response.reason)
            time.sleep(SCOREBOARD_RESIZE_SETTLE_SECONDS)
        scoreboard = self._tagged(terminal_values.SCOREBOARD_PANE_TAG, session_id)
        if scoreboard is not None and scoreboard.lines == SCOREBOARD_HEIGHT:
            return SessionTerminalResult(succeeded=True)
        return SessionTerminalResult(succeeded=False, reason="scoreboard pane did not reach its height")


class _TerminalPaneOpening(_TerminalPaneDiscovery):
    """Open session panes."""

    def open_session_panes(self, session_pane_request: SessionPaneRequest) -> SessionTerminalResult:
        """Open session panes.

        The mirror and scoreboard panes, as one gesture.

        Keep a complete pair in the host tab across daemon restarts.

        Returns:
            The session terminal result.

        """
        session_id = str(session_pane_request.session_id)
        anchor_window_id = terminal_values.WindowId(str(session_pane_request.anchor_window_id))
        outcomes: list[TerminalOutcome] = [
            self._reads.tag_window(
                metadata_models.WindowTagRequest(anchor_window_id, {terminal_values.SESSION_WINDOW_TAG: session_id}),
            ),
            *self._open_pane_pair(session_pane_request, anchor_window_id),
        ]
        # Hand inner focus back to the host pane the splits took it from, which
        # restores the host's window title as the visible tab title.
        outcomes.append(self._plugin.panes.focus_window(pane_models.WindowFocusRequest(anchor_window_id)))
        # Named before the fold, not inside it: a pane process that died on
        # startup is the most useful thing we can say, and `_combined` reports
        # one reason for the whole composite.
        alive = self._confirm_panes_alive(session_pane_request.session_id, session_pane_request.anchor_window_id)
        if not alive.succeeded:
            return alive
        return combined_outcomes(outcomes, "terminal pane setup failed")

    def _open_pane_pair(
        self,
        session_pane_request: SessionPaneRequest,
        anchor_window_id: terminal_values.WindowId,
    ) -> list[TerminalOutcome]:
        """Open the mirror and the scoreboard of the session as one pair.

        The scoreboard program sends its terminal to the mirror process of its
        session, and only a mirror process of the current code listens for it.
        Thus when only one of the two panes is open, for example an old mirror
        whose scoreboard closed, that pane closes first, and both panes open
        again. Replace the pair if the session moved to a different tab.

        Returns:
            The outcome of each close, open and resize.

        """
        session_id = session_pane_request.session_id
        if self._confirm_panes_alive(session_id, session_pane_request.anchor_window_id).succeeded:
            return []
        closed = self._close_owned_panes(session_id)
        if any(not outcome.succeeded for outcome in closed):
            return closed
        return [
            self._open_activity_pane(session_pane_request, anchor_window_id),
            self._open_scoreboard_pane(session_id, anchor_window_id),
            self._settle_scoreboard_height(session_id),
        ]

    def _open_activity_pane(
        self,
        session_pane_request: SessionPaneRequest,
        anchor_window_id: terminal_values.WindowId,
    ) -> pane_results.PaneOpenResponse:
        return self._plugin.panes.open_pane(
            pane_models.PaneOpenRequest(
                command=pane_client.mirror_command(session_pane_request.session_id),
                working_directory="",
                title=MIRROR_PANE_TITLE,
                split=pane_models.SplitAxis.VERTICAL,
                size_percent=session_pane_request.activity_width_percent,
                anchor=pane_models.PaneAnchor(window_id=anchor_window_id),
                same_tab_as=anchor_window_id,
                tags={terminal_values.ACTIVITY_PANE_TAG: str(session_pane_request.session_id)},
                environment=pane_client.MIRROR_ENVIRONMENT,
            ),
        )

    def _open_scoreboard_pane(
        self,
        session_id: SessionId,
        anchor_window_id: terminal_values.WindowId,
    ) -> pane_results.PaneOpenResponse:
        return self._plugin.panes.open_pane(
            pane_models.PaneOpenRequest(
                command=pane_client.scoreboard_command(session_id),
                working_directory="",
                title=SCOREBOARD_PANE_TITLE,
                split=pane_models.SplitAxis.HORIZONTAL,
                size_percent=SCOREBOARD_SIZE_PERCENT,
                anchor=pane_models.PaneAnchor(tag=(terminal_values.ACTIVITY_PANE_TAG, str(session_id))),
                same_tab_as=anchor_window_id,
                tags={terminal_values.SCOREBOARD_PANE_TAG: str(session_id)},
            ),
        )


class _TerminalPaneControls(_TerminalPaneOpening):
    """Close, resize, and configure session panes."""

    def close_session_panes(self, session_id: SessionId) -> SessionTerminalResult:
        """Close session panes.

        Returns:
            The session terminal result.

        """
        return self._close_session_panes(session_id, clear_tab=True)

    def toggle_session_panes(
        self,
        session_id: SessionId,
        activity_width_percent: int,
        anchor_window_id: WindowId | None = None,
    ) -> SessionTerminalResult:
        """Toggle session panes.

        Returns:
            The session terminal result.

        """
        if self.session_panes_are_open(session_id):
            # A toggle-off keeps the tab colour: the session is still running
            # in that tab, only its display panes are gone.
            return self._close_session_panes(session_id, clear_tab=False)
        anchor_window_id = anchor_window_id or self.window_for_session(session_id) or self.current_window()
        if anchor_window_id is None:
            return SessionTerminalResult(succeeded=False, reason="session has no terminal window")
        return self.open_session_panes(SessionPaneRequest(session_id, anchor_window_id, activity_width_percent))

    def resize_activity_pane(self, session_id: SessionId, columns: int) -> SessionTerminalResult:
        """Return the resize activity pane.

        Returns:
            Resize activity pane.

        """
        activity = self._tagged(terminal_values.ACTIVITY_PANE_TAG, session_id)
        if activity is None:
            return SessionTerminalResult(succeeded=False, reason="activity pane is not open")
        response = self._plugin.panes.resize_pane(
            pane_models.PaneResizeRequest(activity.window_id, pane_models.SplitAxis.HORIZONTAL, columns),
        )
        return SessionTerminalResult(response.succeeded, response.reason)

    def activity_pane_geometry(self, session_id: SessionId) -> tuple[int, int] | None:
        """Return the activity pane geometry.

        (activity columns, the row's total columns), or None when the pane
                is not open.

                The row total is the HOST plus the activity pane, not the sum of every
                window in the tab: the scoreboard is stacked inside the activity pane's
                own column, so counting it would count that column twice — which is
                what once under-reported the pane's share and drove the width gestures
                far off their target.

        Returns:
            Activity pane geometry.

        """
        activity = self._tagged(terminal_values.ACTIVITY_PANE_TAG, session_id)
        if activity is None or not activity.columns:
            return None
        host = next(
            (
                window
                for window in self._reads.new()
                if window.tab_id == activity.tab_id and window.is_first_in_tab
            ),
            None,
        )
        if host is None:
            return None
        return activity.columns, host.columns + activity.columns

    def set_activity_pane_width(self, session_id: SessionId, percent: int) -> SessionTerminalResult:
        """Set activity pane width.

        Returns:
            The session terminal result.

        Raises:
            UnsupportedRequestError: If the caller asks for a width outside 1 to 99 percent.

        """
        if not MINIMUM_PANE_WIDTH_PERCENT <= percent <= MAXIMUM_PANE_WIDTH_PERCENT:
            message = "activity pane width must be between 1 and 99 percent"
            raise UnsupportedRequestError(message)
        geometry = self.activity_pane_geometry(session_id)
        if geometry is None:
            return SessionTerminalResult(succeeded=False, reason="activity pane is not open")
        current_columns, total_columns = geometry
        target_columns = round(total_columns * percent / PERCENT_SCALE)
        return self.resize_activity_pane(session_id, target_columns - current_columns)


class _TerminalTabs(_TerminalSessionWindows):
    """Read the focus of session tabs, and rename and style them."""

    def session_tab_focused(self, session_id: SessionId) -> bool:
        """Tell whether the session's tab was in front of the user at the last terminal read.

        Returns:
            True when the tab of the session's window has the keyboard focus.

        """
        focused = tuple(window for window in self._plugin.metadata.last_windows() if window.tab_is_focused)
        return self._live_window(session_id, focused) is not None

    def rename_session_tab(
        self,
        session_id: SessionId,
        title: str,
    ) -> SessionTerminalResult:
        """Set the explicit title of a live session tab.

        A parked session has no tab to update. That is a completed no-op, not
        a terminal failure.

        Returns:
            The session terminal result.

        """
        window_id = self.window_for_session(session_id)
        if window_id is None:
            return SessionTerminalResult(succeeded=True)
        request = tab_models.TabRenameRequest(terminal_values.WindowId(str(window_id)), title)
        response = self._plugin.tabs.rename_tab(request)
        if not response.succeeded and self.window_for_session(session_id) is None:
            return SessionTerminalResult(succeeded=True)
        return SessionTerminalResult(response.succeeded, response.reason)

    def paint_session_tab(
        self,
        session_id: SessionId,
        tab_appearance: terminal_values.TabAppearance,
    ) -> SessionTerminalResult:
        """Paint session tab.

        Returns:
            The session terminal result.

        """
        window_id = self._tab_window(session_id)
        if window_id is None:
            return SessionTerminalResult(succeeded=False, reason="session has no terminal window")
        request = tab_models.TabColorSetRequest(terminal_values.WindowId(str(window_id)), tab_appearance)
        response = self._plugin.tabs.set_tab_color(request)
        return SessionTerminalResult(response.succeeded, response.reason)

    def clear_session_tab(self, session_id: SessionId) -> SessionTerminalResult:
        """Clear session tab.

        Returns:
            The session terminal result.

        """
        window_id = self._tab_window(session_id)
        if window_id is None:
            return SessionTerminalResult(succeeded=False, reason="session has no terminal window")
        request = tab_models.TabColorClearRequest(terminal_values.WindowId(str(window_id)))
        response = self._plugin.tabs.clear_tab_color(request)
        return SessionTerminalResult(response.succeeded, response.reason)

    def _tab_window(self, session_id: SessionId) -> WindowId | None:
        """Return the window of a tab paint, when it is still on screen.

        A paint comes at each status change of the lead, so it uses a recent
        read (`terminal.window_reads`) when that read shows the window. A window
        that the recent read does not show can be new, so the paint reads the
        terminal again before it fails.

        Returns:
            The session's window, or None when a new read does not show it.

        """
        session = self._sessions.find(session_id)
        window_id = None if session is None else session.terminal_window_id
        if not window_id:
            return None
        if self.window_is_live(session_id, window_id, self._reads.recent()):
            return window_id
        return window_id if self.window_is_live(session_id, window_id, self._reads.new()) else None


class TerminalAdapter(_TerminalPaneControls, _TerminalTabs):
    """Provide session-level operations for terminal windows and panes."""

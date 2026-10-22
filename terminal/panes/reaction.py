# Copyright (c) 2026 Zhambyl Yermagambet
"""The panes' own reaction to committed facts: a session appears, a session ends."""

from __future__ import annotations

from typing import TYPE_CHECKING, Protocol

from domain.event_session import SessionFinished, SessionStarted
from harness.contract import CanonicalEventReaction
from terminal.adapter import SessionPaneRequest, SessionTerminalResult

if TYPE_CHECKING:
    from domain.event_base import CanonicalEvent, EventPayload
    from domain.ids import SessionId, WindowId
    from harness.models.session import (
        Session,
    )


# The only facts that open or close panes.
PANE_FACTS = (SessionStarted, SessionFinished)


def _prior_session(session_started: SessionStarted, session_id: SessionId) -> SessionId | None:
    previous = session_started.continued_from
    return None if previous == session_id else previous


class SessionPaneController(Protocol):
    """Control the pane operations used by the reaction."""

    def close_session_panes(self, session_id: SessionId) -> SessionTerminalResult:
        """Close session panes."""
        ...

    def session_panes_are_open(self, session_id: SessionId) -> bool:
        """Test if session panes are open."""
        ...

    def window_hosts_process(
        self,
        window_id: WindowId,
        process_id: int | None,
        process_name: str,
    ) -> bool:
        """Test if a window hosts a process."""
        ...

    def session_for_window(self, window_id: WindowId | None) -> SessionId | None:
        """Return the session that owns the tab of a window."""
        ...

    def open_session_panes(self, session_pane_request: SessionPaneRequest) -> SessionTerminalResult:
        """Open session panes."""
        ...


class SessionFinder(Protocol):
    """Find a session for a pane reaction."""

    def find(self, session_id: SessionId) -> Session | None:
        """Return a session."""
        ...


class PaneWidthReader(Protocol):
    """Read the configured pane width."""

    def width_percent(self, working_directory: str) -> int:
        """Return the pane width percentage."""
        ...


class TabRepainter(Protocol):
    """Paint a session tab again after its window got the session tag."""

    def window_tagged(self, session_id: SessionId) -> None:
        """Paint the colour that a paint before the tag could not show."""
        ...


class PaneCanonicalEventReaction(CanonicalEventReaction):
    """Represent pane canonical event reaction.

    The terminal display: open the session's panes at the window its own
        raw event recorded, close them when the session finishes.
    """

    def __init__(
        self,
        session_pane_controller: SessionPaneController,
        session_finder: SessionFinder,
        pane_width_reader: PaneWidthReader,
        tab_repainter: TabRepainter | None = None,
    ) -> None:
        """Initialize the object."""
        self.terminal = session_pane_controller
        self.sessions = session_finder
        self.widths = pane_width_reader
        self.tabs = tab_repainter

    def react(self, canonical_event: CanonicalEvent[EventPayload]) -> None:
        """Return the react."""
        payload = canonical_event.payload
        if isinstance(payload, SessionFinished):
            self.terminal.close_session_panes(canonical_event.session_id)
        elif isinstance(payload, SessionStarted):
            continued_from = _prior_session(payload, canonical_event.session_id)
            if continued_from is not None:
                self.terminal.close_session_panes(continued_from)
            # Resume observations are emitted only after our launcher opened
            # the exact window.  At that instant its login shell may not have
            # exec'd the harness yet, so waiting for process corroboration
            # would miss the only non-deduplicated start fact and leave the
            # window permanently untagged.
            resumed = payload.resumed_from is not None
            self._open(
                canonical_event.session_id,
                trusted_transfer=continued_from is not None or resumed,
            )

    def _nested_in_live_owner(self, session: Session) -> bool:
        """Tell if another live session runs this session's CLI in its own window.

        The window process list also holds the descendants of its foreground
        process. So a CLI that a session starts from one of its tools, for
        example a print-mode run of the same harness, is in that window too,
        with the same window id.
        It is not a new owner of the window: if it took the window, the owner
        would look displaced and finish while it still runs.

        Returns:
            True when the window belongs to another session whose CLI still runs there.

        """
        owner_id = self.terminal.session_for_window(session.terminal_window_id)
        if owner_id is None or owner_id == session.session_id:
            return False
        owner = self.sessions.find(owner_id)
        if owner is None or owner.plugin is None or owner.harness_process_id is None:
            return False
        if owner.harness_process_id == session.harness_process_id:
            # The same CLI changed its session, so the window moves with it.
            return False
        return session.terminal_window_id is not None and self.terminal.window_hosts_process(
            session.terminal_window_id,
            owner.harness_process_id,
            owner.plugin.harness_info.cli_process_name,
        )

    def _shown(self, session: Session) -> bool:
        """Tell if the panes of a session are open and its window names it.

        One CLI can show another session in its window and then this session
        again, and the panes of this session stay open in that time. Then the
        new run must give the window to this session again.

        Returns:
            True when the window already shows the session with its panes.

        """
        return self.terminal.session_panes_are_open(session.session_id) and (
            self.terminal.session_for_window(session.terminal_window_id) == session.session_id
        )

    def _open(self, session_id: SessionId, *, trusted_transfer: bool = False) -> None:
        # The session-upsert reaction already ran for this whole batch
        # (reaction-outer order), so the row exists and carries the window the
        # same delivery shipped.
        session = self.sessions.find(session_id)
        if session is None or session.terminal_window_id is None:
            return  # headless launch: no anchor, no panes
        if self._shown(session):
            return
        if not trusted_transfer and (
            session.plugin is None
            or not self.terminal.window_hosts_process(
                session.terminal_window_id,
                session.harness_process_id,
                session.plugin.harness_info.cli_process_name,
            )
        ):
            # A child command inherits its window id from its parent. Do not
            # let that copied value retag the parent's tab or open panes in it.
            return
        if not trusted_transfer and self._nested_in_live_owner(session):
            return
        self.terminal.open_session_panes(
            SessionPaneRequest(
                session_id,
                session.terminal_window_id,
                self.widths.width_percent(session.working_directory or ""),
            ),
        )
        if self.tabs is not None:
            self.tabs.window_tagged(session_id)

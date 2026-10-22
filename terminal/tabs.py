# Copyright (c) 2026 Zhambyl Yermagambet
"""The session tab's colour, painted from the actor's status.

The one thing the terminal does in response to the read model rather than to a
gesture: a tab is a status light, and the status is what the writers just
committed. So this is an `AppliedActorListener` — it is told the actor rows one
event produced, after they were written — and NOT a canonical event reaction. A
reaction runs before the writers, where the status is still the previous one.

It paints only what changed. A repaint per event would be a terminal round trip
four times a second per session, for a colour that changes a handful of times a
turn. Some statuses have the same colour (thinking and working, for example),
so a change between them paints nothing.
"""

from __future__ import annotations

from threading import Lock
from typing import TYPE_CHECKING, Protocol

from engine.sessiondata.contract import AppliedActorListener
from terminal.theme import tab_appearance

if TYPE_CHECKING:
    from collections.abc import Sequence

    from domain.actor_state import ActorFacts
    from domain.ids import ActorId, SessionId
    from harness.models.session import (
        Session,
    )
    from terminal.adapter import SessionTerminalResult
    from terminal.models.values import TabAppearance


class SessionTabPainter(Protocol):
    """Paint or clear one session tab."""

    def paint_session_tab(self, session_id: SessionId, tab_appearance: TabAppearance) -> SessionTerminalResult:
        """Paint a session tab."""
        ...

    def clear_session_tab(self, session_id: SessionId) -> SessionTerminalResult:
        """Clear a session tab."""
        ...


class SessionFinder(Protocol):
    """Find a session for its lead actor."""

    def find(self, session_id: SessionId) -> Session | None:
        """Return a session if it exists."""
        ...


class TabColorPainter(AppliedActorListener):
    """One tab per session, coloured by its LEAD actor.

    A tab shows a session, and a session shows its lead: a subagent turning red
    because it asked ITSELF something is not the session asking you anything.
    """

    def __init__(self, session_tab_painter: SessionTabPainter, session_finder: SessionFinder) -> None:
        """Initialize the object."""
        self._terminal = session_tab_painter
        self._sessions = session_finder
        # The colours that each tab must show, and the colours that it got from
        # this painter. None is a cleared tab.
        self._wanted: dict[SessionId, TabAppearance | None] = {}
        self._painted: dict[SessionId, TabAppearance | None] = {}
        # The engine thread paints at a change of the lead, and the pane thread
        # paints after it tags a window.
        self._lock = Lock()

    def applied(self, session_id: SessionId, actors: Sequence[ActorFacts]) -> None:
        """Paint the tab when the colour of the lead's status changed.

        The pane thread tags the window of a new session, and a paint can come
        before the tag. That paint finds no window and fails. The painter keeps
        the colour that the tab must show, and paints it when the pane thread
        tags the window (`window_tagged`) or at the next change of the lead.
        """
        lead = self._lead(session_id, actors)
        if lead is None:
            return
        # A finished session shows no state, so its tab shows no colour.
        appearance = None if lead.status is None else tab_appearance(lead.status)
        with self._lock:
            self._wanted[session_id] = appearance
            self._paint(session_id)

    def window_tagged(self, session_id: SessionId) -> None:
        """Paint the colour that a paint before the window's tag could not show.

        A resumed session can end its last turn before the pane thread tags its
        window. With no later change of the lead, its tab kept no colour.
        """
        with self._lock:
            if session_id in self._wanted:
                self._paint(session_id)

    def _paint(self, session_id: SessionId) -> None:
        appearance = self._wanted[session_id]
        if session_id in self._painted and self._painted[session_id] == appearance:
            return
        if appearance is None:
            outcome = self._terminal.clear_session_tab(session_id)
        else:
            outcome = self._terminal.paint_session_tab(session_id, appearance)
        if outcome.succeeded:
            self._painted[session_id] = appearance
        else:
            self._painted.pop(session_id, None)

    def _lead(
        self,
        session_id: SessionId,
        actors: Sequence[ActorFacts],
    ) -> ActorFacts | None:
        """Return the lead.

        The lead actor among the rows this event wrote, if it wrote one.

                The lead's identity comes from the sessions row rather than the aggregate
                because that row is what control routing already keys on, and it is
                written by the interpreter before any of this runs.

        Returns:
            Lead.

        """
        session = self._sessions.find(session_id)
        lead_actor_id: ActorId | None = None if session is None else session.lead_actor_id
        if lead_actor_id is None:
            return None
        return next((actor for actor in actors if actor.actor_id == lead_actor_id), None)

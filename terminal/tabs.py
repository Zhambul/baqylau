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
        # The colours that each tab got from this painter. None is a cleared tab.
        self._painted: dict[SessionId, TabAppearance | None] = {}

    def applied(self, session_id: SessionId, actors: Sequence[ActorFacts]) -> None:
        """Paint the tab when the colour of the lead's status changed.

        The pane thread tags the window of a new session, and the first paint
        can come before the tag. That paint finds no window and fails, so the
        painter keeps only a colour that it painted, and tries again at the
        next change of the lead.
        """
        lead = self._lead(session_id, actors)
        if lead is None:
            return
        # A finished session shows no state, so its tab shows no colour.
        appearance = None if lead.status is None else tab_appearance(lead.status)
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

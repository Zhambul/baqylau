# Copyright (c) 2026 Zhambyl Yermagambet
"""Find the scope of an extension pane section from the session row only."""

from __future__ import annotations

from typing import TYPE_CHECKING, cast

from api.extensions import terminal_models
from api.extensions.terminal_section_routes import section_request
from domain import lifecycle, session_state
from domain.ids import ActorId, HarnessName, SessionId
from repository.contract.session_data import SessionLead

if TYPE_CHECKING:
    from collections.abc import Collection

    from app.provider_session_storage import SessionDataStore

SESSION = SessionId("session-one")
LEAD = ActorId("session-one:lead")
VIEWPORT_SIZE = 40


class _LeadOnlyStore:
    """Answer only the read of the session row and its lead actor."""

    def lead_sessions(self, session_ids: Collection[SessionId]) -> tuple[SessionLead, ...]:
        facts = session_state.SessionFacts(
            session_id=SESSION,
            harness=HarnessName("claude_code"),
            state=lifecycle.LifecycleState.RUNNING,
            working_directory="/work",
            started_at=1.0,
            lead_actor_id=LEAD,
        )
        return tuple(SessionLead(facts, None) for session_id in session_ids if session_id == SESSION)

    def read(self, _session_id: SessionId) -> None:
        """Fail: the whole aggregate decodes the facts of each actor of the session.

        Raises:
            AssertionError: Always, because a section request must not call it.

        """
        message = "a section request must not read the whole session"
        raise AssertionError(message)


def test_section_scope_reads_only_the_session_row() -> None:
    """Each pane asks every few seconds, so its read must not grow with the actors of the session.

    Before, the request read the whole aggregate. On a session with about 300
    agents, that was about 30% of the daemon time when the machine was quiet.
    """
    store = cast("SessionDataStore", _LeadOnlyStore())

    known = section_request(SESSION, terminal_models.CorePane.MIRROR, VIEWPORT_SIZE, VIEWPORT_SIZE, store)
    unknown = section_request("session-two", terminal_models.CorePane.MIRROR, VIEWPORT_SIZE, VIEWPORT_SIZE, store)

    assert known.scope is not None
    assert (known.scope.session_id, known.scope.actor_id) == (SESSION, LEAD)
    assert unknown.scope is None

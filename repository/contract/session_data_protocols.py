# Copyright (c) 2026 Zhambyl Yermagambet
"""Small protocols for session-data repository operations."""

from __future__ import annotations

from typing import TYPE_CHECKING, Protocol

from repository.contract.session_summaries import SessionSummaries

if TYPE_CHECKING:
    from collections.abc import Collection, Sequence

    from domain.entries import SessionEntry
    from domain.ids import ActorId, CanonicalEventId, SessionId
    from domain.session_state import SessionData
    from repository.contract.session_data import (
        AggregateDelta,
        EntryPage,
        RunningActor,
        SessionDataChanges,
        SessionDelta,
        SessionLead,
    )
    from repository.contract.session_data_page import FactChanges


class SessionDataWrite(Protocol):
    """Write session data and manage its progress."""

    def apply(
        self,
        session_id: SessionId,
        session_data_changes: SessionDataChanges,
        canonical_cursor: int,
    ) -> int:
        """Apply one canonical event to the read model."""
        ...

    def apply_page(self, fact_changes: Sequence[FactChanges], canonical_cursor: int) -> None:
        """Apply the changes of a page of facts and move the progress mark to its last cursor, in one transaction."""
        ...

    def progress(self) -> int:
        """Return the last applied canonical cursor."""
        ...

    def advance_past_extensions(self, canonical_cursor: int) -> None:
        """Skip only verified live extension facts, without display changes or a backward cursor."""
        ...

    def clear(self) -> None:
        """Clear the read model and its progress mark."""
        ...


class SessionDataAggregateRead(SessionSummaries, Protocol):
    """Read session aggregates."""

    def read(self, session_id: SessionId) -> SessionData | None:
        """Read one session aggregate."""
        ...

    def visible(self) -> tuple[SessionData, ...]:
        """Read all visible session aggregates."""
        ...

    def running(self) -> tuple[SessionData, ...]:
        """Read all running session aggregates."""
        ...

    def running_actors(self) -> tuple[RunningActor, ...]:
        """Read the running actors of the running sessions, with no feed read."""
        ...

    def working_directories(self) -> tuple[str, ...]:
        """Read known working directories."""
        ...

    def lead_sessions(self, session_ids: Collection[SessionId]) -> tuple[SessionLead, ...]:
        """Read the named sessions, each with its lead actor."""
        ...

    def high_water_cursor(self) -> int:
        """Return the highest read-model cursor."""
        ...


class SessionDataEntryRead(Protocol):
    """Read session entry feeds and deltas."""

    def entries_page(
        self,
        session_id: SessionId,
        *,
        at: int | None = None,
        before: int | None = None,
        limit: int = 200,
        actor_id: ActorId | None = None,
    ) -> EntryPage:
        """Read one page of session entries."""
        ...

    def entry(self, session_id: SessionId, entry_id: CanonicalEventId) -> SessionEntry | None:
        """Read one entry of the specified session."""
        ...

    def entries_of_types(
        self,
        session_id: SessionId,
        entry_types: Sequence[str],
    ) -> tuple[SessionEntry, ...]:
        """Read all entries of the specified types."""
        ...

    def pending_attention(self, session_id: SessionId) -> tuple[SessionEntry, ...]:
        """Read unanswered session attention."""
        ...

    def delta(self, session_id: SessionId, cursor: int, entry_cursor: int | None = None) -> SessionDelta:
        """Read changes for one session after a cursor."""
        ...

    def changed_after(self, cursor: int) -> AggregateDelta:
        """Read aggregate changes after a cursor."""
        ...

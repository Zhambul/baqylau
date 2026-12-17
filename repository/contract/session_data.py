# Copyright (c) 2026 Zhambyl Yermagambet
"""The read model: the aggregate, the feed, and the one write that commits both.

Everything the frontends see lives in three tables, and this is the whole door
to them. The write side commits the effect of a page of canonical events on the
aggregate AND on the feed, with the progress mark, in one transaction — because a
reader that could observe half an event would show a message whose actor does
not exist yet. `apply` is the same write for a page of one event.

The read side is five statements, all indexed: the snapshot, the entries page,
and the three deltas a stream polls. None of them touches the canonical log.
"""

from __future__ import annotations

from dataclasses import dataclass

from baqylau_extension_api.models import record_changes

from domain.actor_state import ActorFacts
from domain.entries import SessionEntry
from domain.ids import ActorId, HarnessName, SessionId
from domain.session_state import SessionFacts
from repository.contract.session_data_protocols import (
    SessionDataAggregateRead,
    SessionDataEntryRead,
    SessionDataWrite,
)


@dataclass(frozen=True)
class SessionDataChanges:
    """One event's whole effect on the read model.

    The writers do not write. Each returns its piece of this, the loop collects
    them, and `apply` commits the lot under one revision — which is what makes
    "everything after cursor C" answerable across both kinds of change.
    """

    entries: tuple[SessionEntry, ...] = ()
    records: tuple[record_changes.RecordChange, ...] = ()
    session: SessionFacts | None = None
    actors: tuple[ActorFacts, ...] = ()

    @property
    def empty(self) -> bool:
        """Whether the page is empty."""
        return not any((self.entries, self.records, self.session, self.actors))


@dataclass(frozen=True)
class SessionDelta:
    """What one session changed after a cursor, and how far the reading got.

    The `cursor` is the whole reason this is one object and not three reads: a
    stream's frame id has to be the highest revision it SAW, and an aggregate
    row's revision is a column rather than part of what it holds — so a caller
    given only rows could never advance past an aggregate-only change, and would
    re-send it every quarter second forever.
    """

    session: SessionFacts | None
    actors: tuple[ActorFacts, ...]
    entries: tuple[SessionEntry, ...]
    cursor: int
    view_revision: int = 0
    # The highest entry row that the reader has now. A projection commits its entries
    # after the core entries of the same fact, with that fact's canonical cursor, so
    # the canonical cursor alone cannot find them; their row cursors are new.
    entry_cursor: int = 0
    # False when the read stopped at its content budget. Then the reader reads again
    # at once from this delta's cursor, without a wait for a new change.
    complete: bool = True

    @property
    def empty(self) -> bool:
        """Whether the delta is empty."""
        return self.session is None and not self.actors and not self.entries


@dataclass(frozen=True)
class AggregateDelta:
    """Represent aggregate delta.

    The changed aggregate rows, across both tables — what the global stream
        sends. Rows, not whole aggregates: a session whose one actor changed should
        not re-send the other nine, and every row names the session it belongs to.
    """

    sessions: tuple[SessionFacts, ...]
    actors: tuple[ActorFacts, ...]
    cursor: int
    view_revision: int = 0

    @property
    def empty(self) -> bool:
        """Whether the aggregate delta is empty."""
        return not self.sessions and not self.actors


@dataclass(frozen=True)
class SessionLead:
    """The session row and its named lead actor, without child actor rows."""

    session: SessionFacts
    lead: ActorFacts | None


@dataclass(frozen=True)
class RunningActor:
    """A running actor of a running session, with no other facts."""

    session_id: SessionId
    actor_id: ActorId
    harness: HarnessName


@dataclass(frozen=True)
class EntryPage:
    """One page of the feed, oldest first.

    `oldest_cursor` is where the NEXT page back starts from, and `has_more` says
    whether there is one — both read in the same transaction as the items, so a
    page cannot disagree with itself.
    """

    entries: tuple[SessionEntry, ...]
    oldest_cursor: int
    has_more: bool
    # The stream tracks the entire session, including rows outside this actor page.
    entry_cursor: int | None = None


class SessionDataRepository(
    SessionDataWrite,
    SessionDataAggregateRead,
    SessionDataEntryRead,
):
    """Represent the complete session-data repository."""

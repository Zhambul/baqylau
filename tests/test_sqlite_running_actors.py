# Copyright (c) 2026 Zhambyl Yermagambet
"""Name the running actors of the running sessions with no session aggregate read.

The engine reads them at the start and at the end of each batch, to know the
extension source scopes. Before, it read the full running aggregates and the
newest feed time of each running session for this.
"""

from __future__ import annotations

import dataclasses
from typing import TYPE_CHECKING

from domain import ids, lifecycle, messaging
from repository.contract import session_data as session_data_contract
from tests import canonical_sessiondata_api_values as api_values, sqlite_feed_support as feeds

if TYPE_CHECKING:
    from pathlib import Path

CHILD = ids.ActorId("session-one:child")
FINISHED_CHILD = ids.ActorId("session-one:finished-child")
OTHER_SESSION = ids.SessionId("session-two")


def test_running_actors_skip_finished_actors(tmp_path: Path) -> None:
    """A finished child and the actors of a finished session have no running identity."""
    repository = feeds.feed_store(tmp_path / "main.db", 0)
    child = dataclasses.replace(api_values.ACTOR, actor_id=CHILD, role=messaging.ActorRole.CHILD)
    finished_child = dataclasses.replace(child, actor_id=FINISHED_CHILD, state=lifecycle.LifecycleState.FINISHED)
    repository.apply(api_values.SESSION, session_data_contract.SessionDataChanges(actors=(child, finished_child)), 2)
    repository.apply(OTHER_SESSION, _finished_session(), 3)

    assert repository.running_actors() == (
        session_data_contract.RunningActor(api_values.SESSION, CHILD, api_values.FACTS.harness),
        session_data_contract.RunningActor(api_values.SESSION, api_values.LEAD, api_values.FACTS.harness),
    )


def _finished_session() -> session_data_contract.SessionDataChanges:
    facts = dataclasses.replace(
        api_values.FACTS, session_id=OTHER_SESSION, state=lifecycle.LifecycleState.FINISHED, finished_at=1.0,
    )
    lead = dataclasses.replace(api_values.ACTOR, session_id=OTHER_SESSION, actor_id=ids.ActorId("session-two:lead"))
    return session_data_contract.SessionDataChanges(session=facts, actors=(lead,))

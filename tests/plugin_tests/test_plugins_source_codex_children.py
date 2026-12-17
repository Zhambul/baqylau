# Copyright (c) 2026 Zhambyl Yermagambet
"""The Codex sub-agents of a lead session are read at each depth."""

from __future__ import annotations

import json
from typing import TYPE_CHECKING

from domain import ids as domain_ids
from harness.impl.codex import ids_session, ids_session_types
from harness.impl.codex.canonical.source_catalog import codex_session_id
from harness.impl.codex.canonical.source_readers import CodexRolloutRawEventSource
from harness.impl.codex.canonical.sources import CodexRawEventSources
from harness.models.session import Session
from tests.plugin_tests import vocabulary as fixture

if TYPE_CHECKING:
    from pathlib import Path

    from harness import contract as harness_contract

LEAD = "01a13f55-5804-75f2-bf3a-e49193ec276b"
CHILD = "01a13f55-73de-7b12-81fe-6e88d6aa1723"
GRANDCHILD = "01a13f56-0a11-7b12-81fe-6e88d6aa1724"
LEAD_ACTOR = domain_ids.ActorId(f"{LEAD}:lead")
LEAD_SESSION = domain_ids.SessionId(LEAD)
CHILD_ACTOR = ids_session.actor_id_from_codex(ids_session_types.CodexActorId(CHILD))
# 2026-10-15T11:32:00Z. A child starts its first turn after its fork time.
FORK_EPOCH = 1792063920


def test_grandchild_is_read_for_the_lead(tmp_path: Path) -> None:
    """Read a grandchild rollout for the lead session, with its spawning child as its parent.

    Codex multi-agent v2 lets a child agent start its own child. The rollout
    of that grandchild names the child as its parent. Before, only a rollout
    whose parent was the lead was read, so no session read the grandchild.
    """
    day = tmp_path / "sessions" / "2026" / "10" / "15"
    day.mkdir(parents=True)
    lead_path = _rollout(day, LEAD, None, 0)
    _rollout(day, CHILD, LEAD, 1)
    _rollout(day, GRANDCHILD, CHILD, 2)
    session = Session(LEAD_SESSION, LEAD_ACTOR, str(lead_path), str(tmp_path))

    sources = CodexRawEventSources(str(tmp_path)).for_session(session)

    assert _parent_actors(sources) == {CHILD: LEAD_ACTOR, GRANDCHILD: CHILD_ACTOR}


def _rollout(day: Path, thread: str, parent: str | None, depth: int) -> Path:
    path = day / f"rollout-2026-10-15T19-32-0{depth}-{thread}.jsonl"
    records = (_session_meta(thread, parent, depth), _turn_start(thread, depth))
    text = "\n".join(json.dumps(record) for record in records)
    path.write_text(f"{text}\n", encoding=fixture.TEXT_ENCODING)
    return path


def _session_meta(thread: str, parent: str | None, depth: int) -> dict[str, object]:
    stamp = f"2026-10-15T11:32:0{depth}.000Z"
    payload: dict[str, object] = {"session_id": LEAD, fixture.ID_FIELD: thread, "timestamp": stamp}
    if parent is None:
        payload |= {"source": "cli", "thread_source": "user"}
    else:
        spawn = {"parent_thread_id": parent, "depth": depth}
        payload |= {"source": {"subagent": {"thread_spawn": spawn}}, "thread_source": "subagent"}
    return {fixture.TYPE_FIELD: fixture.SESSION_META_ID, fixture.PAYLOAD_FIELD: payload}


def _turn_start(thread: str, depth: int) -> dict[str, object]:
    turn_start = {
        fixture.TYPE_FIELD: fixture.TASK_STARTED_ID,
        fixture.TURN_ID_FIELD: f"{thread}-turn",
        fixture.STARTED_AT: FORK_EPOCH + depth + 1,
    }
    return {fixture.TYPE_FIELD: fixture.EVENT_MSG_ID, fixture.PAYLOAD_FIELD: turn_start}


def _parent_actors(
    sources: tuple[harness_contract.HarnessRawEventSource, ...],
) -> dict[str, domain_ids.ActorId | None]:
    rollouts = [source for source in sources if isinstance(source, CodexRolloutRawEventSource)]
    children = [source for source in rollouts if source.context.parent_actor_id is not None]
    return {codex_session_id(source.source_path): source.context.parent_actor_id for source in children}


def test_one_catalog_per_pull(tmp_path: Path) -> None:
    """A new rollout becomes available on the next pull, including a file with a late header."""
    day = tmp_path / "sessions" / "2026" / "10" / "15"
    day.mkdir(parents=True)
    lead_path = _rollout(day, LEAD, None, 0)
    session = Session(LEAD_SESSION, LEAD_ACTOR, str(lead_path), str(tmp_path))
    collection = CodexRawEventSources(str(tmp_path))
    cycle = object()
    first = collection.for_session_in_cycle(session, cycle)
    child_path = _rollout(day, CHILD, LEAD, 1)
    assert collection.for_session_in_cycle(session, cycle) == first
    assert _parent_actors(collection.for_session_in_cycle(session, object())) == {CHILD: LEAD_ACTOR}

    child_path.unlink()
    assert collection.for_session_in_cycle(session, object()) == first
    child_path.touch()
    assert collection.for_session_in_cycle(session, object()) == first
    _rollout(day, CHILD, LEAD, 1)
    assert _parent_actors(collection.for_session_in_cycle(session, object())) == {CHILD: LEAD_ACTOR}

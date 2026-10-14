# Copyright (c) 2026 Zhambyl Yermagambet
"""Count the OpenCode2 model calls that have no step, from the usage total of the session."""

from __future__ import annotations

import json
from functools import partial
from types import MappingProxyType
from typing import TYPE_CHECKING

from domain.ids import ActorId, SessionId
from tests.e2e_replay import opencode2_replay_support as replay_support

if TYPE_CHECKING:
    from pathlib import Path

SESSION_ID = "ses_compactionUsage"
LEAD = ActorId(f"{SESSION_ID}:lead")
COMPACTION_TURN = "evt_compactTurn"
# The usage total of the session after its compaction: the greeting step read
# 128 cached tokens, and the compaction call read 812160.
CACHE_READ = 812288
TOTAL_COST = "0.005572334"
USAGE_TOTAL: MappingProxyType[str, object] = MappingProxyType({
    "cost": float(TOTAL_COST),
    "tokens": {"input": 7143, "output": 2348, "reasoning": 1092, "cache": {"read": CACHE_READ, "write": 0}},
})


# Harness limit: opencode2 only. Only OpenCode2 reports a compaction call in a session usage total.
def test_compaction_usage_is_counted(tmp_path: Path) -> None:
    """Count the tokens and the cost of a compaction, which has no model step.

    OpenCode2 reports a compaction and a title call only in the usage total
    of the session.
    """
    lines = replay_support.fixture_lines("audit_opencode2_greeting.jsonl", SESSION_ID)
    lines.extend(_compaction(lines[-1]))
    replayed = replay_support.replay(tmp_path, SESSION_ID, lines)

    state = replayed.application.session_data.read(SessionId(SESSION_ID))
    assert state is not None
    usage = next(actor.usage for actor in state.actors if actor.actor_id == LEAD)
    assert (usage.tokens.cache_read_tokens, str(usage.cost_in_usd)) == (CACHE_READ, TOTAL_COST)


def _compaction(template: str) -> list[str]:
    """Compact the session in a second turn, as OpenCode2 does after a manual compaction.

    Returns:
        The records of the compaction turn.

    """
    turn_record = partial(_record, template)
    return [
        turn_record(COMPACTION_TURN, "session.execution.started"),
        turn_record("evt_compactStarted", "session.compaction.started", reason="manual"),
        turn_record("evt_compactUsage", "session.usage.updated", **USAGE_TOTAL),
        turn_record("evt_compactEnded", "session.compaction.ended", reason="manual", text="## Objective"),
        turn_record("evt_compactTurnEnd", "session.execution.succeeded"),
    ]


def _record(template: str, identity: str, event_type: str, **details: object) -> str:
    record = json.loads(template)
    record["event"] = {"id": identity, "type": event_type, "data": {"sessionID": SESSION_ID, **details}}
    record["turn_id"] = COMPACTION_TURN
    record["message"] = None
    return json.dumps(record)

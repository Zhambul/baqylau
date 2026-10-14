# Copyright (c) 2026 Zhambyl Yermagambet
"""Check the actor state across runs: usage after a resume, and when activity starts and ends."""

from __future__ import annotations

import pytest

from tests import (
    canonical_sessiondata_fixtures as session_fixtures,
    canonical_sessiondata_folding as folding,
    canonical_sessiondata_values as session_values,
)
from tests.canonical_sessiondata_components import domain as session_domain

# The running totals of two runs. The second run starts again from zero, and
# it reports its last total two times.
FIRST_RUN_TOTALS = (300, 500)
SECOND_RUN_TOTALS = (40, 40, 70)
ALL_RUNS_INPUT_TOKENS = 570
START_TIME = 100.0
SUBAGENT_FINISH_TIME = 150.0
SUBAGENT_ACTIVE_SECONDS = 50.0


def test_resumed_run_keeps_earlier_usage() -> None:
    """Keep the usage of the earlier runs when a resumed run counts again from zero.

    A resumed Codex session writes to the same rollout, and its running total
    starts again at zero (rollout 01a07a77: 366,718,136 input tokens, then
    192,623). The same total can come again, and it adds nothing.
    """
    state = folding.fold(
        *session_fixtures.alive(),
        *(_running_total(input_tokens) for input_tokens in (*FIRST_RUN_TOTALS, *SECOND_RUN_TOTALS)),
    )
    tokens = folding.actor_from(state).usage.tokens
    assert (tokens.input_tokens, tokens.output_tokens) == (ALL_RUNS_INPUT_TOKENS, ALL_RUNS_INPUT_TOKENS // 10)


def test_session_start_opens_no_active_time() -> None:
    """Keep an idle lead inactive until it gets work.

    A resumed session, or a session with no first prompt, waits at its prompt.
    Active time starts with a prompt or a turn, not with the start of the run.
    """
    state = folding.fold(
        folding.committed(session_fixtures.started(), cursor=1, occurred_at=START_TIME),
        _lead_start(),
    )
    lead = folding.actor_from(state)
    assert lead.status == session_domain.actor_state.ActorStatus.IDLE
    assert lead.statistics.active_since_internal is None


def test_finished_subagent_stops_its_active_time() -> None:
    """Close the active time of a subagent when it finishes, and show no status.

    A Claude Code subagent has no turn facts. Its finish is its only end.
    """
    state = folding.fold(
        *session_fixtures.alive(),
        _subagent_fact(
            session_domain.event_actor.ActorStarted(
                session_values.CHILD_ACTOR_NAME, session_domain.messaging.ActorRole.CHILD,
            ),
            START_TIME,
        ),
        _subagent_fact(
            session_domain.event_resource.FileAccessed(
                "/work/a.py", session_domain.outcomes.FileAction.READ, session_domain.outcomes.Outcome.SUCCEEDED,
            ),
            START_TIME,
        ),
        _subagent_fact(session_domain.event_actor.ActorFinished(None), SUBAGENT_FINISH_TIME),
    )
    subagent = folding.actor_from(state, session_values.CHILD)
    assert subagent.statistics.active_since_internal is None
    assert subagent.statistics.active_seconds == pytest.approx(SUBAGENT_ACTIVE_SECONDS)
    assert subagent.status is None


def _running_total(input_tokens: int) -> session_domain.event_telemetry.UsageReported:
    return session_domain.event_telemetry.UsageReported(
        scope=session_domain.usage.UsageScope.SESSION,
        subject_id=session_values.LEAD_ACTOR_LABEL,
        model=None,
        account=None,
        tokens=session_domain.usage.TokenUsage(input_tokens=input_tokens, output_tokens=input_tokens // 10),
        cumulative=True,
        cost_in_usd=None,
    )


def _lead_start() -> session_domain.event_base.CanonicalEvent[session_domain.event_base.EventPayload]:
    return folding.committed(
        session_domain.event_actor.ActorStarted(
            session_values.CLAUDE_ACTOR_NAME, session_domain.messaging.ActorRole.LEAD,
        ),
        cursor=2,
        occurred_at=START_TIME,
    )


def _subagent_fact(
    payload: session_domain.event_base.EventPayload, occurred_at: float,
) -> session_domain.event_base.CanonicalEvent[session_domain.event_base.EventPayload]:
    return folding.committed(
        payload, actor_id=session_values.CHILD, parent_actor_id=session_values.LEAD, occurred_at=occurred_at,
    )

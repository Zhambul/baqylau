# Copyright (c) 2026 Zhambyl Yermagambet
"""Check that a late record of a finished actor does not give it a status again."""

from __future__ import annotations

from tests import (
    canonical_sessiondata_end_support as end_support,
    canonical_sessiondata_fixtures as session_fixtures,
    canonical_sessiondata_folding as folding,
    canonical_sessiondata_values as session_values,
)
from tests.canonical_sessiondata_components import domain as session_domain


def test_late_record_of_finished_child_no_status() -> None:
    """Keep a finished child without status and active time when its late records come.

    Live: in session bef2755d the SubagentStop hook came before the last
    transcript records of a teammate, and the finished teammate showed
    `working` or `thinking` for good.
    """
    state = folding.fold(
        *session_fixtures.alive(),
        end_support.child_fact(end_support.child_start(), end_support.CHILD_START_TIME),
        end_support.child_fact(session_domain.event_actor.ActorFinished(None), end_support.CHILD_FINISH_TIME),
        end_support.child_fact(
            session_domain.event_conversation.ReasoningCreated(
                session_domain.ids.ReasoningId("reasoning-one"), session_domain.content.TextContent("late"),
            ),
            end_support.LATE_RECORD_TIME,
        ),
        end_support.child_fact(end_support.shell(session_values.PRIMARY_SHELL_ID), end_support.LATE_RECORD_TIME),
    )
    child = folding.actor_from(state, session_values.CHILD)
    assert child.state == session_values.FINISHED_STATE
    assert child.status is None
    assert child.statistics.active_since_internal is None


def test_restarted_child_gets_status_again() -> None:
    """Give a child its status again when it starts again after its finish."""
    state = folding.fold(
        *session_fixtures.alive(),
        end_support.child_fact(end_support.child_start(), end_support.CHILD_START_TIME),
        end_support.child_fact(session_domain.event_actor.ActorFinished(None), end_support.CHILD_FINISH_TIME),
        end_support.child_fact(end_support.child_start(), end_support.SESSION_END_TIME),
        end_support.child_fact(end_support.shell(session_values.PRIMARY_SHELL_ID), end_support.SESSION_END_TIME),
    )
    child = folding.actor_from(state, session_values.CHILD)
    assert child.state == session_values.RUNNING_STATE
    assert child.status == session_values.EXECUTING_STATE
    assert child.statistics.active_since_internal == end_support.SESSION_END_TIME

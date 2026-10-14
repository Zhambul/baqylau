# Copyright (c) 2026 Zhambyl Yermagambet
"""Check what the end of a session does to each actor."""

from __future__ import annotations

from tests import (
    canonical_sessiondata_end_support as end_support,
    canonical_sessiondata_fixtures as session_fixtures,
    canonical_sessiondata_folding as folding,
    canonical_sessiondata_values as session_values,
)
from tests.canonical_sessiondata_components import domain as session_domain

MONITOR_SHELL_ID = session_domain.ids.ShellId("monitor-one")


def test_session_end_closes_every_active_time() -> None:
    """Close the active time of a child that still works when the session ends.

    Live: session e5268079 showed 9 finished children as active, and their
    active time grew with the clock for 25 days.
    """
    state = folding.fold(
        *session_fixtures.alive(),
        end_support.child_fact(end_support.child_start(), end_support.CHILD_START_TIME),
        end_support.child_fact(end_support.shell(session_values.PRIMARY_SHELL_ID), end_support.CHILD_START_TIME),
        end_support.session_end(),
    )
    child = folding.actor_from(state, session_values.CHILD)
    assert child.state == session_values.FINISHED_STATE
    assert child.statistics.active_since_internal is None
    assert child.statistics.active_seconds == end_support.SESSION_END_TIME - end_support.CHILD_START_TIME


def test_session_end_keeps_earlier_finish_time() -> None:
    """Keep the finish time of a child that ended before its session.

    Live: session e5268079 gave a 4-minute subagent the finish time of the
    session, two days later.
    """
    state = folding.fold(
        *session_fixtures.alive(),
        end_support.child_fact(end_support.child_start(), end_support.CHILD_START_TIME),
        end_support.child_fact(session_domain.event_actor.ActorFinished(None), end_support.CHILD_FINISH_TIME),
        end_support.session_end(),
    )
    assert folding.actor_from(state, session_values.CHILD).finished_at == end_support.CHILD_FINISH_TIME
    assert folding.lead_from(state).finished_at == end_support.SESSION_END_TIME


def test_late_fact_after_session_end_no_status() -> None:
    """Show no status for the lead of a finished session when a late fact comes.

    Live: in sessions 644f5ab9 and 77830900 the SessionEnd hook came before the
    transcript record of the killed task, and the finished lead showed
    `awaiting_response` again.
    """
    lead = folding.lead_from(
        folding.fold(
            *session_fixtures.alive(),
            session_domain.event_conversation.TurnStarted(None),
            end_support.shell(session_values.BACKGROUND_SHELL_ID, session_domain.outcomes.ExecutionMode.BACKGROUND),
            session_fixtures.succeeded_turn(),
            end_support.session_end(),
            session_domain.event_shell.ShellOutputFinished(
                session_values.BACKGROUND_SHELL_ID, session_domain.outcomes.Outcome.CANCELLED,
            ),
        ),
    )
    assert lead.status is None


def test_resume_forgets_monitor_of_ended_run() -> None:
    """Forget the monitor of a run that ended when the session resumes.

    Live: session fabc6eef ended with a `while true` monitor still running.
    A Claude resume keeps the session id, so the resumed lead waited for it
    for good.
    """
    lead = folding.lead_from(
        folding.fold(
            *session_fixtures.alive(),
            session_domain.event_conversation.TurnStarted(None),
            end_support.shell(MONITOR_SHELL_ID, session_domain.outcomes.ExecutionMode.MONITOR),
            session_fixtures.succeeded_turn(),
            end_support.session_end(),
            *session_fixtures.alive(),
            session_domain.event_conversation.TurnStarted(None),
            session_fixtures.succeeded_turn(),
        ),
    )
    assert lead.background.running_shell_ids == ()
    assert lead.status == session_values.AWAITING_RESPONSE_STATE


def test_resume_forgets_dialog_of_ended_run() -> None:
    """Forget the open dialog and the running assignment of a run that ended."""
    lead = folding.lead_from(
        folding.fold(
            *session_fixtures.alive(),
            session_domain.event_conversation.TurnStarted(None),
            session_domain.event_actor.ActorAssignmentStarted(
                session_values.FIRST_ASSIGNMENT_ID, session_domain.content.TextContent("review"),
            ),
            session_domain.event_work.QuestionAsked(session_values.QUESTION_ATTENTION_ID, ()),
            end_support.session_end(),
            *session_fixtures.alive(),
            session_domain.event_conversation.TurnStarted(None),
            end_support.shell(session_values.PRIMARY_SHELL_ID),
            session_domain.event_shell.ShellFinished(
                session_values.PRIMARY_SHELL_ID, session_domain.outcomes.Outcome.SUCCEEDED, None, 0,
            ),
        ),
    )
    assert lead.pending_attention_internal == ()
    assert lead.running_assignment_ids_internal == ()
    assert lead.status == session_values.WORKING_STATE

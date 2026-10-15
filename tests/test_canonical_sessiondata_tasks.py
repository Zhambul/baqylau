# Copyright (c) 2026 Zhambyl Yermagambet
"""Test canonical sessiondata tasks."""

from __future__ import annotations

import pytest

from tests import (
    canonical_sessiondata_fixtures as session_fixtures,
    canonical_sessiondata_folding as folding,
    canonical_sessiondata_values as session_values,
)
from tests.canonical_sessiondata_components import domain as session_domain


@pytest.mark.parametrize(("state", "reason"), [
    (session_domain.work_state.GoalState.ACTIVE, None),
    (session_domain.work_state.GoalState.BLOCKED, "waiting for access"),
    (session_domain.work_state.GoalState.COMPLETED, None),
])
def test_goal_keeps_its_state_and_reason(state: session_domain.work_state.GoalState, reason: str | None) -> None:
    """Keep each goal state and its reason."""
    goal = folding.session_after(
        *session_fixtures.alive(),
        session_domain.event_work.GoalChanged(
            session_values.SHIP_PROMPT, state, reason,
        ),
    ).goal
    assert goal is not None
    assert (goal.state, goal.reason) == (state, reason)


def test_cleared_goal_is_absent() -> None:
    """Remove an active goal when it is cleared."""
    assert (
        folding.session_after(
            *session_fixtures.alive(),
            session_domain.event_work.GoalChanged(
                session_values.SHIP_PROMPT, session_domain.work_state.GoalState.ACTIVE, None,
            ),
            session_domain.event_work.GoalChanged(None, session_domain.work_state.GoalState.CLEARED, None),
        ).goal
        is None
    )


def test_change_with_no_objective_keeps_it() -> None:
    """Keep the objective when a change names a new state and no objective.

    A usage limit names no objective. Before, it removed the objective, so
    the goal did not show.
    """
    goal_state = session_domain.work_state.GoalState
    goal = folding.session_after(
        *session_fixtures.alive(),
        session_domain.event_work.GoalChanged(session_values.SHIP_PROMPT, goal_state.ACTIVE, None),
        session_domain.event_work.GoalChanged(None, goal_state.USAGE_LIMITED, "rate_limit"),
    ).goal
    assert goal is not None
    assert (goal.objective, goal.state, goal.reason) == (
        session_values.SHIP_PROMPT, goal_state.USAGE_LIMITED, "rate_limit",
    )


@pytest.mark.parametrize("known_state", [None, session_domain.work_state.GoalState.COMPLETED])
def test_change_with_no_objective_makes_no_goal(known_state: session_domain.work_state.GoalState | None) -> None:
    """Change no goal with a change that has no objective when no goal is known or the goal is complete."""
    known = (
        ()
        if known_state is None
        else (session_domain.event_work.GoalChanged(session_values.SHIP_PROMPT, known_state, None),)
    )
    goal = folding.session_after(
        *session_fixtures.alive(),
        *known,
        session_domain.event_work.GoalChanged(None, session_domain.work_state.GoalState.USAGE_LIMITED, "rate_limit"),
    ).goal
    goal_state = None if goal is None else goal.state
    assert goal_state == known_state


def test_list_fact_orders_tasks_and_decides_which() -> None:
    """Verify the list fact orders the tasks and decides which belong.

    Two facts, two jobs: what a task IS, and which tasks there are. A task the
        list stopped naming is gone from it even though its own last state stands.
    """
    first = session_domain.event_work.TaskChanged(
        session_values.FIRST_TASK_ID,
        session_values.FIRST_TASK_TEXT,
        None,
        session_domain.work_state.TaskState.COMPLETED,
        session_values.LEAD,
    )
    second = session_domain.event_work.TaskChanged(
        session_values.SECOND_TASK_ID,
        "Change it",
        None,
        session_domain.work_state.TaskState.IN_PROGRESS,
        session_values.LEAD,
    )
    state = folding.fold(
        *session_fixtures.alive(),
        second,
        first,
        session_domain.event_work.TaskListChanged(
            session_values.TASK_LIST_ID,
            (session_values.FIRST_TASK_ID, session_values.SECOND_TASK_ID),
        ),
    )
    task_subjects = [task.subject for task in folding.session_from(state).tasks]
    assert task_subjects == [session_values.FIRST_TASK_TEXT, "Change it"]

    dropped = folding.fold(
        *session_fixtures.alive(),
        first,
        second,
        session_domain.event_work.TaskListChanged(session_values.TASK_LIST_ID, (session_values.SECOND_TASK_ID,)),
    )
    assert [task.task_id for task in folding.session_from(dropped).tasks] == [session_values.SECOND_TASK_ID]


def test_task_nobody_has_listed_yet_still_belongs() -> None:
    """Verify a task nobody has listed yet still belongs to the session."""
    state = folding.fold(
        *session_fixtures.alive(),
        session_domain.event_work.TaskChanged(
            session_values.FIRST_TASK_ID,
            session_values.FIRST_TASK_TEXT,
            None,
            session_domain.work_state.TaskState.PENDING,
            None,
        ),
    )
    assert [task.task_id for task in folding.session_from(state).tasks] == [session_values.FIRST_TASK_ID]


def test_emptied_task_list_has_no_tasks() -> None:
    """Show no task when the list of the session becomes empty.

    Claude Code deletes every task file, or Codex sends an empty plan. An empty
    list is a list with no tasks, not a missing list.
    """
    state = folding.fold(
        *session_fixtures.alive(),
        session_domain.event_work.TaskChanged(
            session_values.FIRST_TASK_ID,
            session_values.FIRST_TASK_TEXT,
            None,
            session_domain.work_state.TaskState.COMPLETED,
            session_values.LEAD,
        ),
        session_domain.event_work.TaskListChanged(session_values.TASK_LIST_ID, (session_values.FIRST_TASK_ID,)),
        session_domain.event_work.TaskListChanged(session_values.TASK_LIST_ID, ()),
    )
    assert folding.session_from(state).tasks == ()

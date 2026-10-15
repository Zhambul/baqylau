# Copyright (c) 2026 Zhambyl Yermagambet
"""Close a Codex plan and a lost turn at the next turn start, also after a restart."""

from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING

import pytest

from domain import event_conversation, event_shell, event_work, outcomes
from harness.impl.codex import ids_conversation, ids_conversation_types
from harness.impl.codex.canonical.translator import CodexCanonicalTranslator
from tests.plugin_tests import codex_rollout_support as lines, vocabulary as fixture

if TYPE_CHECKING:
    from pathlib import Path

    from domain.event_base import CanonicalEvent, EventPayload
    from harness.models.raw_events import RawEvent

PLAN_MODE = "plan"
PLAN_TURN = "turn-plan"
NEXT_TURN = "turn-next"
LOST_TURN = "turn-lost"
FORK_TIME = "2026-09-14T03:00:00+00:00"
FORK_MARGIN_SECONDS = 100
PLAN_FACTS = (event_work.PlanProposed, event_work.PlanResolved)


@pytest.mark.parametrize(
    ("mode", "state"),
    [("default", outcomes.PlanState.APPROVED), (PLAN_MODE, outcomes.PlanState.CHANGES_REQUESTED)],
)
def test_next_turn_resolves_the_plan(tmp_path: Path, mode: str, state: outcomes.PlanState) -> None:
    """Resolve a plan that the person answered in the Codex terminal.

    Before, no Codex record resolved a plan, so its card and its buttons
    stayed on the session page after Codex started to implement it.
    """
    rollout = lines.rollout_lines(tmp_path, [
        lines.task_started(PLAN_TURN, PLAN_MODE),
        lines.plan_completed(PLAN_TURN),
        lines.task_complete(PLAN_TURN),
        lines.task_started(NEXT_TURN, mode),
    ])

    events = _translated(CodexCanonicalTranslator(), rollout)

    proposed = [event.payload for event in events if isinstance(event.payload, event_work.PlanProposed)]
    resolved = [event.payload for event in events if isinstance(event.payload, event_work.PlanResolved)]
    assert [plan.attention_id for plan in resolved] == [proposed[0].attention_id]
    assert [plan.state for plan in resolved] == [state]


def test_rewind_page_turn_resolves_the_plan(tmp_path: Path) -> None:
    """Resolve a plan when the next turn starts in the history page of a rewind.

    Codex 0.156 continues a session in a page file after a rewind. Before,
    the open plan was kept by file, so the turn start in the page did not
    resolve it, and its card stayed until the session ended.
    """
    translator = CodexCanonicalTranslator()
    first_file = lines.rollout_lines(tmp_path, [
        lines.task_started(PLAN_TURN, PLAN_MODE),
        lines.plan_completed(PLAN_TURN),
        lines.task_complete(PLAN_TURN),
    ])
    (tmp_path / "page").mkdir()
    page = lines.rollout_lines(tmp_path / "page", [lines.task_started(NEXT_TURN)])

    events = _translated(translator, first_file) + _translated(translator, page)

    plans = [event.payload for event in events if isinstance(event.payload, PLAN_FACTS)]
    assert [type(plan) for plan in plans] == list(PLAN_FACTS)
    assert plans[0].attention_id == plans[1].attention_id


def test_restart_resolves_the_plan(tmp_path: Path) -> None:
    """Resolve a plan when the daemon restarted while the plan waited for the person.

    Before, only translator memory knew the open plan. A plan waits for the
    person, so a restart in that gap is likely. After it, the plan card and
    its buttons stayed on the session page until the session ended.
    """
    rollout = lines.rollout_lines(tmp_path, [
        lines.task_started(PLAN_TURN, PLAN_MODE),
        lines.plan_completed(PLAN_TURN),
        lines.task_complete(PLAN_TURN),
        lines.task_started(NEXT_TURN),
    ])
    before_restart = _translated(CodexCanonicalTranslator(), rollout[:-1])

    events = _translated(CodexCanonicalTranslator(), rollout[-1:])

    proposed = [event.payload for event in before_restart if isinstance(event.payload, event_work.PlanProposed)]
    resolved = [event.payload for event in events if isinstance(event.payload, event_work.PlanResolved)]
    assert [plan.attention_id for plan in resolved] == [proposed[0].attention_id]
    assert [plan.state for plan in resolved] == [outcomes.PlanState.APPROVED]


def test_restart_keeps_parent_plan_of_child_copy(tmp_path: Path) -> None:
    """Leave the parent's plan alone when a child rollout starts with a copy of it."""
    fork_seconds = datetime.fromisoformat(FORK_TIME).timestamp()
    rollout = lines.rollout_lines(tmp_path, [
        {
            fixture.TYPE_FIELD: fixture.SESSION_META_ID,
            fixture.PAYLOAD_FIELD: {"timestamp": FORK_TIME, "thread_source": "subagent"},
        },
        lines.task_started(PLAN_TURN, PLAN_MODE, started_at=fork_seconds - FORK_MARGIN_SECONDS),
        lines.plan_completed(PLAN_TURN),
        lines.task_complete(PLAN_TURN),
        lines.task_started(NEXT_TURN, started_at=fork_seconds + 1),
    ])

    events = _translated(CodexCanonicalTranslator(), rollout[-1:])

    assert not any(isinstance(event.payload, event_work.PlanResolved) for event in events)


def test_restart_ends_lost_turn_and_its_command(tmp_path: Path) -> None:
    """End a turn with no end record when the daemon restarted before the next turn.

    Before, only translator memory knew the open turn. After a restart the
    turn, and the command in it, stayed running until the session ended.
    """
    rollout = lines.rollout_lines(tmp_path, [
        lines.task_started(LOST_TURN),
        lines.exec_call("call-hang", LOST_TURN, "npx vitest run"),
        lines.task_started(NEXT_TURN),
    ])
    _translated(CodexCanonicalTranslator(), rollout[:-1])

    events = _translated(CodexCanonicalTranslator(), rollout[-1:])

    lost_turn = ids_conversation.turn_id_from_codex(ids_conversation_types.CodexTurnId(LOST_TURN))
    lost_facts = [type(event.payload) for event in events if event.turn_id == lost_turn]
    assert lost_facts == [event_conversation.TurnAborted, event_shell.ShellFinished]


def test_restart_keeps_parent_turn_of_child_copy(tmp_path: Path) -> None:
    """Leave the parent's turn alone when a child rollout starts with a copy of it."""
    fork_seconds = datetime.fromisoformat(FORK_TIME).timestamp()
    rollout = lines.rollout_lines(tmp_path, [
        {
            fixture.TYPE_FIELD: fixture.SESSION_META_ID,
            fixture.PAYLOAD_FIELD: {"timestamp": FORK_TIME, "thread_source": "subagent"},
        },
        lines.task_started(LOST_TURN, started_at=fork_seconds - FORK_MARGIN_SECONDS),
        lines.task_started(NEXT_TURN, started_at=fork_seconds + 1),
    ])

    events = _translated(CodexCanonicalTranslator(), rollout[-1:])

    assert not any(isinstance(event.payload, event_conversation.TurnAborted) for event in events)


def _translated(
    translator: CodexCanonicalTranslator, raw_events: list[RawEvent],
) -> list[CanonicalEvent[EventPayload]]:
    return [event for line in raw_events for event in translator.translate(line).canonical_events]

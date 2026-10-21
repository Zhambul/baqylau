# Copyright (c) 2026 Zhambyl Yermagambet
"""Check the status of an actor when a source tells a fact after a later fact."""

from __future__ import annotations

from tests import (
    canonical_sessiondata_fixtures as session_fixtures,
    canonical_sessiondata_values as session_values,
)
from tests.canonical_sessiondata_components import domain as session_domain


def test_late_turn_facts_keep_the_question() -> None:
    """Keep a waiting question shown when facts of its turn come after it.

    Live e2e (Claude Code 2.1.306): the PreToolUse hook of the question came
        before the first read of the transcript. The turn start from the
        transcript came after the question and showed the lead as thinking.
    """
    assert (
        session_fixtures.status_after(
            session_domain.event_work.QuestionAsked(session_values.QUESTION_ATTENTION_ID, ()),
            session_domain.event_conversation.TurnStarted(None),
            session_domain.event_conversation.ReasoningCreated(
                session_domain.ids.ReasoningId("r1"),
                session_domain.content.TextContent("Ask which path to use."),
            ),
        )
        == session_domain.actor_state.ActorStatus.AWAITING_ATTENTION
    )

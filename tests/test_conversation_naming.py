# Copyright (c) 2026 Zhambyl Yermagambet
"""Check the title from the first answer on the dashboard and the terminal."""

from __future__ import annotations

from dataclasses import replace
from typing import TYPE_CHECKING, cast
from unittest.mock import Mock

import pytest

from app.provider_session_writers import session_listeners
from domain import content, event_conversation, event_session, ids, messaging, work_state
from engine.interpret.translators import AutomaticTitleTranslator
from harness.impl.definitions import definitions
from naming.jobs import NamingJobWorker
from naming.reaction import ConversationNamingListener
from naming.renamer import SessionRenamer
from repository.impl.sqlite.canonical_events import SqliteCanonicalEventRepository
from repository.impl.sqlite.naming import SqliteNamingJobRepository
from repository.impl.sqlite.raw_events import SqliteRawEventRepository
from tests import (
    automatic_naming_models_one as models,
    automatic_naming_models_two as adapters,
    automatic_naming_namer_helper,
    automatic_naming_session_helper,
    canonical_sessiondata_fixtures as fixtures,
    canonical_sessiondata_folding as folding,
    canonical_sessiondata_loop_support as support,
    canonical_sessiondata_values as values,
)

if TYPE_CHECKING:
    from pathlib import Path

    from terminal.adapter import TerminalAdapter

REQUEST = event_conversation.MessageCreated(
    ids.MessageId("request"), messaging.MessageRole.USER, content.TextContent("https://example.com/issue"),
    messaging.MessagePhase.PROMPT, None,
)
ANSWER = event_conversation.MessageCreated(
    ids.MessageId("answer"), messaging.MessageRole.ASSISTANT, content.TextContent("The adapter reuses a round ID."),
    messaging.MessagePhase.END_TURN, None,
)
PROGRESS = replace(
    ANSWER, message_id=ids.MessageId("progress"), content=content.TextContent("Opening the link."),
    phase=messaging.MessagePhase.INTERMEDIATE,
)
LATER = replace(ANSWER, message_id=ids.MessageId("later"), content=content.TextContent("Later answer"))
INITIAL = event_session.SessionTitleChanged("Review the link", work_state.TitleOrigin.AUTOMATIC)
TITLE = "Duplicate adapter round IDs"
MANUAL = event_session.SessionTitleChanged("My chosen title", work_state.TitleOrigin.CUSTOM)
HARNESS_NAMES = tuple(definition.name for definition in definitions())


@pytest.mark.parametrize("harness", HARNESS_NAMES)
def test_only_the_lead_answer_queues_a_title(naming_jobs: SqliteNamingJobRepository, harness: ids.HarnessName) -> None:
    """Ignore progress, empty answers, child messages, and sessions with manual titles."""
    listener = ConversationNamingListener(naming_jobs)
    facts = folding.session_after(*fixtures.alive(), REQUEST, INITIAL)
    event = replace(folding.committed(ANSWER), harness=harness)
    listener.applied(event, None)
    listener.applied(event, replace(facts, custom_title_internal=MANUAL.title))
    listener.applied(replace(event, actor_id=values.CHILD), facts)
    listener.applied(replace(event, payload=PROGRESS), facts)
    listener.applied(replace(event, payload=replace(ANSWER, content=content.TextContent(" "))), facts)
    listener.applied(replace(event, payload=replace(ANSWER, recipient_actor_id=values.CHILD)), facts)
    assert naming_jobs.claim_next() is None

    listener.applied(event, facts)
    claimed = naming_jobs.claim_next()
    assert claimed is not None
    restarted = SqliteNamingJobRepository(naming_jobs.database)
    assert restarted.claim_next() == claimed
    restarted.complete(claimed.key, TITLE)
    ConversationNamingListener(restarted).applied(event, facts)
    assert restarted.claim_next() is None


def test_first_answer_names_the_dashboard_and_tab(tmp_path: Path) -> None:
    """Run the queue, record the observation, and commit the title to the shared read model."""
    loop, read_model, audit = support.loop_over(
        tmp_path, (*fixtures.alive(), REQUEST, INITIAL, PROGRESS, ANSWER, LATER),
    )
    database = read_model.sqlite_database
    jobs = SqliteNamingJobRepository(database)
    terminal = adapters.RecordingTitleAdapter()
    renamer = SessionRenamer(cast("TerminalAdapter", terminal))
    loop.dependencies = replace(loop.dependencies, session_listeners=session_listeners.build(renamer, jobs))
    loop.tick()
    assert fixtures.required_data(read_model).session.title == INITIAL.title

    model = models.FixedModels((TITLE,))
    raw = models.RawEvents()
    namer = automatic_naming_namer_helper.namer(model, jobs, raw)
    namer.read_model = read_model
    sessions = Mock()
    sessions.find.return_value = replace(automatic_naming_session_helper.session(), lead_actor_id=values.LEAD)
    worker = NamingJobWorker(jobs, sessions, namer)
    assert worker.tick()
    assert not worker.tick()
    (request,) = model.prompts
    assert "example.com/issue" in request.prompt
    assert "reuses a round ID" in request.prompt
    assert "Opening the link" not in request.prompt
    assert "Later answer" not in request.prompt

    (observation,) = raw.events
    SqliteRawEventRepository(database).record((observation,))
    translated = AutomaticTitleTranslator().translate(observation)
    SqliteCanonicalEventRepository(database).record_translation(observation, "1", translated, observation.observed_at)
    loop.tick()
    assert not audit.failures
    assert fixtures.required_data(read_model).session.title == TITLE
    assert terminal.calls == [(values.SESSION, INITIAL.title), (values.SESSION, TITLE)]


def test_conversation_title_has_priority_only_over_generated_names() -> None:
    """Keep a manual title even when the user set it during the model call."""
    title = event_session.SessionTitleChanged(TITLE, work_state.TitleOrigin.CONVERSATION)
    assert folding.session_after(*fixtures.alive(), title, INITIAL).title == TITLE
    assert folding.session_after(*fixtures.alive(), MANUAL, title).title == MANUAL.title
    assert folding.session_after(*fixtures.alive(), title, MANUAL).title == MANUAL.title


def test_disabled_session_does_not_send_its_messages_to_another_provider(
    naming_jobs: SqliteNamingJobRepository,
) -> None:
    """Skip an answer that was already in the queue when the harness was disabled."""
    facts = folding.session_after(*fixtures.alive(), REQUEST, INITIAL)
    ConversationNamingListener(naming_jobs).applied(folding.committed(ANSWER), facts)
    sessions = Mock()
    sessions.find.return_value = automatic_naming_session_helper.session()
    namer = Mock()
    worker = NamingJobWorker(naming_jobs, sessions, namer, hidden_harnesses=lambda: (facts.harness,))
    assert worker.tick()
    namer.conversation_name.assert_not_called()

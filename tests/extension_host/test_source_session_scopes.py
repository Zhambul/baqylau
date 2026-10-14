# Copyright (c) 2026 Zhambyl Yermagambet
"""Select complete active actor scopes from the core aggregate read protocol."""

from unittest.mock import Mock

from baqylau_extension_api.models.scopes import InstallationScope, SessionScope

from domain import ids
from extensions.source_scopes import ActiveExtensionScopes, SessionSourceScopes
from repository.contract.session_data import RunningActor
from repository.contract.session_data_protocols import SessionDataAggregateRead

SESSION = ids.SessionId("session")
HARNESS = ids.HarnessName("test")
LEAD = ids.ActorId("lead")
CHILD = ids.ActorId("child")


def test_every_running_actor_has_a_source_scope() -> None:
    """The lead and child have distinct scopes."""
    sessions = Mock(spec=SessionDataAggregateRead, running_actors=Mock(return_value=_running()))
    scopes = SessionSourceScopes(sessions, ActiveExtensionScopes(Mock()))
    assert set(scopes.source_scopes()) == {
        InstallationScope(), SessionScope(session_id=SESSION, actor_id=LEAD, harness=HARNESS),
        SessionScope(session_id=SESSION, actor_id=CHILD, harness=HARNESS),
    }


def test_finished_sessions_remove_actor_scopes() -> None:
    """A source pass reads current core state instead of keeping finished actor identities."""
    sessions = Mock(spec=SessionDataAggregateRead, running_actors=Mock(return_value=_running()))
    scopes = SessionSourceScopes(sessions, ActiveExtensionScopes(Mock()))
    assert SessionScope(session_id=SESSION, actor_id=LEAD, harness=HARNESS) in scopes.source_scopes()
    sessions.running_actors.return_value = ()
    assert scopes.source_scopes() == (InstallationScope(),)


def test_source_scopes_read_no_session_aggregate() -> None:
    """The engine reads the scopes two times in each batch, so they must not read the aggregates and the feed."""
    sessions = Mock(spec=SessionDataAggregateRead, running_actors=Mock(return_value=_running()))
    SessionSourceScopes(sessions, ActiveExtensionScopes(Mock())).source_scopes()
    sessions.running.assert_not_called()


def _running() -> tuple[RunningActor, ...]:
    return (
        RunningActor(session_id=SESSION, actor_id=LEAD, harness=HARNESS),
        RunningActor(session_id=SESSION, actor_id=CHILD, harness=HARNESS),
    )

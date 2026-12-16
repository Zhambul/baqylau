# Copyright (c) 2026 Zhambyl Yermagambet
"""Check application reads during a session stream wait."""

import asyncio
from dataclasses import replace
from unittest.mock import Mock

import pytest

from api import sse
from api.sessiondata import stream_session_frames, stream_session_models, stream_session_updates
from core.change_signal import ChangeSignal
from repository.contract.session_data import SessionDelta
from tests.canonical_sessiondata_api_stream_models import SessionApplicationSnapshots
from tests.canonical_sessiondata_api_values import FACTS, SESSION


async def _read_during_terminal_wait() -> None:
    signal = ChangeSignal()
    repository = Mock()
    repository.delta.side_effect = [SessionDelta(FACTS, (), (), 1), SessionDelta(FACTS, (), (), 2)]
    application = Mock()
    services = stream_session_models.SessionStreamServices(repository, Mock(), application, signal)
    stream = stream_session_frames.session_frames(services, SESSION, stream_session_models.SessionStreamPosition(0))
    assert "id: 1" in await asyncio.wait_for(anext(stream), 1)
    signal.publish()
    assert "id: 2" in await asyncio.wait_for(anext(stream), 1)
    await stream.aclose()


def test_slow_terminal_does_not_stop_the_feed(monkeypatch: pytest.MonkeyPatch) -> None:
    """Send both the first page and a later change while the terminal read waits."""
    started = asyncio.Event()
    stopped = asyncio.Event()

    async def blocked(*_args: object) -> str:
        started.set()
        try:
            await asyncio.Event().wait()
        finally:
            stopped.set()
        raise AssertionError

    monkeypatch.setattr(stream_session_updates, "next_application_frame", blocked)
    asyncio.run(_read_during_terminal_wait())
    assert started.is_set() and stopped.is_set()


def test_poll_skips_unchanged_application(monkeypatch: pytest.MonkeyPatch) -> None:
    """Send only a changed snapshot after the initial application frame."""
    initial = SessionApplicationSnapshots().snapshot(SESSION)
    service = Mock()
    service.snapshot.side_effect = [initial, replace(initial, composer=replace(initial.composer, draft=None))]
    state = stream_session_models.SessionFrameState(0, initial, 0)
    monkeypatch.setattr(stream_session_updates, "APPLICATION_POLL_SECONDS", 0)
    frame = asyncio.run(stream_session_updates.next_application_frame(service, SESSION, state))
    assert "event: application" in frame
    assert state.application is not None and state.application.composer.draft is None


async def _read_without_application() -> None:
    repository = Mock()
    repository.delta.return_value = SessionDelta(FACTS, (), (), 1)
    application = Mock()
    services = stream_session_models.SessionStreamServices(repository, Mock(), application)
    position = stream_session_models.SessionStreamPosition(0)
    stream = stream_session_frames.session_frames(services, SESSION, position, include_application=False)
    assert "event: sessionData" in await anext(stream)
    await stream.aclose()
    application.snapshot.assert_not_called()


def test_application_can_be_excluded() -> None:
    """Do not read application state when the client excludes it."""
    asyncio.run(_read_without_application())


async def _due_heartbeat() -> str | None:
    now = asyncio.get_running_loop().time()
    state = stream_session_models.SessionFrameState(0, None, now - sse.STREAM_HEARTBEAT_SECONDS)
    waiting = stream_session_updates.wait_frame(asyncio.Event(), None, state)
    return await asyncio.wait_for(waiting, 1)


def test_due_heartbeat_is_sent_at_once() -> None:
    """A change notice that brought no frame does not move the next heartbeat.

    Each notice started the full wait again, so a quiet session's stream sent
    its first beat after up to twice the heartbeat time.
    """
    assert asyncio.run(_due_heartbeat()) == sse.BEAT

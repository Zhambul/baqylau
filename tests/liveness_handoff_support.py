# Copyright (c) 2026 Zhambyl Yermagambet
"""Scan the liveness of running sessions through the raw event puller, as the engine does."""

from __future__ import annotations

from types import SimpleNamespace
from typing import TYPE_CHECKING, cast

import psutil

from domain import ids
from engine.interpret.puller import RawEventPuller
from harness.models.interrupts import InterruptRegistry
from harness.models.session import Session

if TYPE_CHECKING:
    from collections.abc import Iterable, Mapping, Sequence

    from engine.interpret.dependencies import InterpreterDependencies
    from harness.contract import HarnessPlugin, TerminalWindows
    from harness.models.raw_events import RawEvent

DISPLACED = "displaced"
WINDOW_ID = ids.WindowId("1")
SCANS = 3


class RawEventStore:
    """Keep raw events and the last position of each source, like the raw event store."""

    def __init__(self) -> None:
        """Start with no raw events."""
        self.recorded: list[RawEvent] = []
        self.positions: dict[str, str] = {}

    def latest_positions(self, identities: Iterable[str]) -> Mapping[str, str]:
        """Return the last position of each known source.

        Returns:
            The positions by source identity.

        """
        return {identity: self.positions[identity] for identity in identities if identity in self.positions}

    def record(self, raw_events: Sequence[RawEvent]) -> None:
        """Keep the raw events and the last position of their sources."""
        self.recorded.extend(raw_events)
        for raw_event in raw_events:
            self.positions[raw_event.source_identity] = raw_event.source_position


class Scans:
    """Scan running sessions, newest first, like the sessions store gives them."""

    def __init__(self, running: tuple[Session, ...]) -> None:
        """Build the puller over the running sessions."""
        self.raw_events = RawEventStore()
        dependencies = SimpleNamespace(
            repositories=SimpleNamespace(
                sessions=SimpleNamespace(watchable=lambda: running),
                raw_events=self.raw_events,
                shell_output=SimpleNamespace(find_for_session=lambda _session_id: ()),
            ),
            services=SimpleNamespace(interrupts=InterruptRegistry()),
            runtime=SimpleNamespace(terminal=None),
        )
        self._puller = RawEventPuller(
            cast("InterpreterDependencies", dependencies), lambda _where, _context: None,
        )

    def displaced(self, terminal_windows: TerminalWindows) -> list[str]:
        """Scan the sessions a few times, each time with a new terminal read of the same windows.

        Returns:
            The sessions that liveness finished as displaced, until now.

        """
        for _ in range(SCANS):
            # A new tuple is a new read: one read used again confirms no new owner.
            self._puller.pull(tuple(iter(terminal_windows)))
        return self._displaced()

    def displaced_in_one_read(self, terminal_windows: TerminalWindows) -> list[str]:
        """Scan the sessions a few times with one terminal read, as source passes in one second do.

        Returns:
            The sessions that liveness finished as displaced, until now.

        """
        for _ in range(SCANS):
            self._puller.pull(terminal_windows)
        return self._displaced()

    def _displaced(self) -> list[str]:
        return [
            str(raw_event.session_id) for raw_event in self.raw_events.recorded
            if raw_event.source_position == DISPLACED
        ]


def cli_session(session_id: str, process_id: int, *, reports_terminal_detach: bool = False) -> Session:
    """Make a running session whose CLI is a live process in the window.

    Returns:
        The session row with its plugin.

    """
    plugin = SimpleNamespace(
        harness_info=SimpleNamespace(
            name=ids.HarnessName("claude_code"), cli_process_name=psutil.Process(process_id).name(),
            reports_terminal_detach=reports_terminal_detach,
        ),
        sources=SimpleNamespace(for_session=lambda _session: ()),
    )
    return Session(
        ids.SessionId(session_id), ids.ActorId(f"{session_id}:lead"), f"/work/{session_id}.jsonl", "/work",
        terminal_window_id=WINDOW_ID, harness_process_id=process_id, plugin=cast("HarnessPlugin", plugin),
    )

# Copyright (c) 2026 Zhambyl Yermagambet
"""Provide a pulled source and a raw event store that counts its position reads."""

from __future__ import annotations

from typing import TYPE_CHECKING

from domain import ids
from harness.models.raw_events import RawEvent
from tests import liveness_handoff_support as handoff

if TYPE_CHECKING:
    from collections.abc import Iterable, Mapping

SOURCE = "test:transcript:one"
SESSION_ID = "session-one"


class Transcript:
    """A pulled source whose lines are positions 1, 2, 3, and so on."""

    source_identity = SOURCE

    def __init__(self) -> None:
        """Start with one line."""
        self.lines = 1
        self.failing = False

    def watch_paths(self) -> tuple[str, ...]:
        """Watch no file.

        Returns:
            No path.

        """
        return ()

    def read(self, after_position: str | None) -> tuple[RawEvent, ...]:
        """Return the lines after a position.

        Returns:
            The new lines as raw events.

        Raises:
            OSError: When the test makes the source fail.

        """
        if self.failing:
            raise OSError
        new_lines = range(int(after_position or 0), self.lines)
        return tuple(map(raw_event, new_lines))


class CountingStore(handoff.RawEventStore):
    """Count the reads of the source position."""

    def __init__(self) -> None:
        """Start with no reads."""
        super().__init__()
        self.source_reads = 0

    def latest_positions(self, identities: Iterable[str]) -> Mapping[str, str]:
        """Count one read of the source position.

        Returns:
            The positions by source identity.

        """
        polled = tuple(identities)
        self.source_reads += SOURCE in polled
        return super().latest_positions(polled)

    def source_positions(self) -> list[str]:
        """Read the recorded positions of the source.

        Returns:
            The positions in record order.

        """
        return [event.source_position for event in self.recorded if event.source_identity == SOURCE]


def raw_event(index: int) -> RawEvent:
    """Make the raw event of the source line after `index` lines.

    Returns:
        The raw event.

    """
    line = index + 1
    return RawEvent(
        raw_event_id=ids.RawEventId(f"{SOURCE}:{line}"),
        harness=ids.HarnessName("claude_code"),
        source_type="transcript",
        source_name="one.jsonl",
        source_position=str(line),
        session_id=ids.SessionId(SESSION_ID),
        actor_id=ids.ActorId(f"{SESSION_ID}:lead"),
        parent_actor_id=None,
        observed_at=1.0,
        encoding="jsonl",
        payload=b"{}",
        source_identity=SOURCE,
    )

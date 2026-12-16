# Copyright (c) 2026 Zhambyl Yermagambet
"""Watch native Grok state files without polling the CLI."""

import hashlib
import time
from pathlib import Path

from domain import ids
from harness.contract import HarnessRawEventSource, HarnessRawEventSources
from harness.impl.grok import state
from harness.impl.grok.definition import HARNESS
from harness.models.raw_events import RawEvent
from harness.models.session import Session


class StateSource(HarnessRawEventSource):
    """Record changes to one value. A rewrite of the same value has no effect."""

    def __init__(self, session: Session, path: Path) -> None:
        """Bind the reader to a session."""
        self.session = session
        self.path = path
        self.source_identity = f"grok:state:{session.session_id}:{path.name}"

    def watch_paths(self) -> tuple[str, ...]:
        """Return the native file to watch.

        Returns:
            One file path.

        """
        return (str(self.path),)

    def read(self, after_position: str | None) -> tuple[RawEvent, ...]:
        """Read a complete value after an atomic save.

        Returns:
            The new value when the file changed.

        """
        try:
            stamp, payload = self._read()
        except OSError:
            return ()
        digest = hashlib.sha256(payload).hexdigest()
        if not payload or (after_position and after_position.endswith(digest)):
            return ()
        position = f"{stamp}:{digest}"
        return (
            RawEvent(
                raw_event_id=ids.RawEventId(f"{self.source_identity}:{position}"),
                harness=HARNESS,
                source_type="state",
                source_name=self.path.name,
                source_position=position,
                session_id=self.session.session_id,
                actor_id=self.session.lead_actor_id,
                parent_actor_id=None,
                observed_at=time.time(),
                encoding="json" if self.path.name == state.USAGE else "text",
                payload=payload,
                source_identity=self.source_identity,
            ),
        )

    def _read(self) -> tuple[int, bytes]:
        stamp = self.path.stat().st_mtime_ns
        return stamp, state.observation(self.path, self.path.read_bytes())


class GrokSources(HarnessRawEventSources):
    """Use the session directory that the hook gateway selected."""

    def for_session(self, session: Session) -> tuple[StateSource, ...]:
        """Build the readers.

        Returns:
            One source per native file.

        """
        directory = Path(session.source_reference)
        return tuple(
            StateSource(session, directory / name)
            for name in (
                state.MODEL,
                state.EFFORT,
                state.META,
                state.USAGE,
            )
        )

    def release_session(self, session_id: ids.SessionId) -> None:
        """No open files remain between reads."""

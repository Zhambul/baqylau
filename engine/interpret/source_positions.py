# Copyright (c) 2026 Zhambyl Yermagambet
"""Keep the last recorded position of each pulled source."""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Mapping

    from repository.contract.facts import RawEventRepository


class SourcePositions:
    """Read the resume position of a pulled source from the store only once.

    Each file notice pulls about 100 sources, and each store answer reads one
    row of the large raw event table. Only the puller records pulled
    sources, so after the first read the position that it recorded is the
    same as the store's.
    """

    def __init__(self, raw_event_repository: RawEventRepository) -> None:
        """Start with no known source."""
        self._raw_events = raw_event_repository
        # The position of each polled source, or None for a source with no record.
        self._by_source: dict[str, str | None] = {}

    def resume_from(self, identities: tuple[str, ...]) -> Mapping[str, str]:
        """Return the recorded position of each source, and forget the sources that are gone.

        Returns:
            The position of each source that has a record.

        """
        polled = {identity: self._by_source[identity] for identity in identities if identity in self._by_source}
        new = tuple(identity for identity in identities if identity not in polled)
        if new:
            stored = self._raw_events.latest_positions(new)
            polled.update({identity: stored.get(identity) for identity in new})
        self._by_source = polled
        return {identity: position for identity, position in polled.items() if position is not None}

    def recorded(self, identity: str, position: str | None) -> None:
        """Keep the position after a complete read of one source."""
        if identity:
            self._by_source[identity] = position

    def forget(self, identity: str) -> None:
        """Read the position from the store again, after a read that can have recorded a part."""
        self._by_source.pop(identity, None)

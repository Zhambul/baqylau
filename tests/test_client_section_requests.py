# Copyright (c) 2026 Zhambyl Yermagambet
"""A session pane with no extension section asks the daemon for its sections twice a minute.

Each scoreboard asked every two seconds, also when no extension added a
section to it, and almost no pane has a section.
"""

from __future__ import annotations

import time
from typing import TYPE_CHECKING

from tests import test_client_loading

if TYPE_CHECKING:
    import pytest

WIDTH = 80
SECONDS_IN_A_MINUTE = 60
EMPTY_REQUESTS_IN_A_MINUTE = 2
SHOWN_REQUESTS_IN_A_MINUTE = 30
SECTION_REPLY = b'{"views":[{"title":"Deploy","blocks":[]}],"unavailable":[]}'
EMPTY_REPLY = b'{"views":[],"unavailable":[]}'


class _Daemon:
    """Give the same sections at each read, and count the reads."""

    def __init__(self, reply: bytes) -> None:
        self.reply = reply
        self.reads = 0

    def get(self, _path: str, *_arguments: object) -> bytes:
        """Read the sections.

        Returns:
            The fixed reply.

        """
        self.reads += 1
        return self.reply


def _requests_in_a_minute(monkeypatch: pytest.MonkeyPatch, reply: bytes) -> int:
    """Ask for the sections once a second, as the scoreboard clock does.

    Returns:
        The count of reads in one minute.

    """
    sections = test_client_loading.load_shared("_extension_sections")
    now = [1000.0]
    daemon = _Daemon(reply)
    monkeypatch.setattr(time, "monotonic", lambda: now[0])
    monkeypatch.setattr(sections._daemon, "get", daemon.get)  # noqa: SLF001 -- Count the section reads.
    cache = sections.SectionCache("127.0.0.1", 1, "session-sections", "scoreboard")
    for _ in range(SECONDS_IN_A_MINUTE):
        cache.current(WIDTH)
        now[0] += 1
    return daemon.reads


def test_pane_without_sections_asks_rarely(monkeypatch: pytest.MonkeyPatch) -> None:
    """A pane asks twice a minute when it has no section, and every two seconds when it has one."""
    assert _requests_in_a_minute(monkeypatch, EMPTY_REPLY) == EMPTY_REQUESTS_IN_A_MINUTE
    assert _requests_in_a_minute(monkeypatch, SECTION_REPLY) == SHOWN_REQUESTS_IN_A_MINUTE


def test_sections_say_when_they_are_old(monkeypatch: pytest.MonkeyPatch) -> None:
    """A scoreboard that sleeps wakes when its sections are old: 30 s with no section, 2 s with one."""
    sections = test_client_loading.load_shared("_extension_sections")
    now = [1000.0]
    monkeypatch.setattr(time, "monotonic", lambda: now[0])
    for reply, refresh_seconds in ((EMPTY_REPLY, sections.EMPTY_REFRESH_SECONDS), (SECTION_REPLY, 2.0)):
        monkeypatch.setattr(sections._daemon, "get", _Daemon(reply).get)  # noqa: SLF001 -- Give the section reply.
        cache = sections.SectionCache("127.0.0.1", 1, "session-sections", "scoreboard")
        cache.current(WIDTH)
        now[0] += 1
        assert cache.refresh_in() == refresh_seconds - 1

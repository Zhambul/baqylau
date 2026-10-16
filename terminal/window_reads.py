# Copyright (c) 2026 Zhambyl Yermagambet
"""Read the terminal windows, and use one read again for a short time.

The notifier scan and the tab paint come many times each second in a busy
daemon, and each read is a full window list that the terminal must make (about
3 ms of terminal CPU). They use a read of the last `SHARED_READ_SECONDS`. The
engine sample and each action on a window read the terminal again.
"""

from __future__ import annotations

import time
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Callable

    from terminal.contract import TerminalMetadata
    from terminal.models.metadata import WindowTagRequest, WindowTagResponse
    from terminal.models.values import WindowInfo

# Shorter than the one second of the engine's terminal sample, so that each
# engine sample is a new read: liveness confirms a changed window owner only
# with a second, new read.
SHARED_READ_SECONDS = 0.5


class WindowReads:
    """Read the windows of one terminal, and keep the time of the last read."""

    def __init__(self, terminal_metadata: TerminalMetadata, clock: Callable[[], float] = time.monotonic) -> None:
        """Initialize the object."""
        self._metadata = terminal_metadata
        self._clock = clock
        self._read_at: float | None = None

    def new(self) -> tuple[WindowInfo, ...]:
        """Read the terminal windows again.

        Returns:
            The windows of the new read.

        """
        windows = self._metadata.windows()
        self._read_at = self._clock()
        return windows

    def recent(self) -> tuple[WindowInfo, ...]:
        """Use the last read when it is at most `SHARED_READ_SECONDS` old; otherwise read again.

        Returns:
            The windows of a recent read.

        """
        read_at = self._read_at
        if read_at is not None and self._clock() - read_at < SHARED_READ_SECONDS:
            return self._metadata.last_windows()
        return self.new()

    def tag_window(self, window_tag_request: WindowTagRequest) -> WindowTagResponse:
        """Tag a window. The last read does not show the new tags, so the next recent read is a new read.

        Returns:
            The tag update result.

        """
        response = self._metadata.tag_window(window_tag_request)
        self._read_at = None
        return response

# Copyright (c) 2026 Zhambyl Yermagambet
"""Define terminal session discovery and resume contracts."""

from __future__ import annotations

from typing import TYPE_CHECKING, Protocol

from terminal.models.values import SESSION_WINDOW_TAG, WindowInfo

if TYPE_CHECKING:
    from domain.ids import HarnessName, SessionId, WindowId
    from harness.models.session import LocatedSession

type TerminalWindows = tuple[WindowInfo, ...]


def terminal_window_session(window_info: WindowInfo) -> str | None:
    """Return the session tag from one terminal window.

    Returns:
        The session tag.

    """
    return window_info.tags.get(SESSION_WINDOW_TAG)


def window_runs_session(windows: TerminalWindows, session_id: SessionId, resume_options: frozenset[str]) -> bool:
    """Return whether a terminal window runs the session now.

    A launcher uses this to refuse a resume of a live session, because a
    second process of one session writes the same native records.

    The session tag comes after the hook, the engine and the pane, so the
    process of an untagged window that resumes the session also counts. The
    command line of a tagged window can name an old session, because a
    harness can change its session in the same process.

    Returns:
        True when a window has the session tag, or an untagged window has a
        process whose command gives the session ID after a resume option.

    """
    if session_id in {terminal_window_session(window) for window in windows}:
        return True
    untagged = (window for window in windows if not terminal_window_session(window))
    return any(
        _resumes(process.command, session_id, resume_options) for window in untagged for process in window.processes
    )


def _resumes(command: tuple[str, ...], session_id: SessionId, resume_options: frozenset[str]) -> bool:
    if session_id not in command[1:]:
        return False
    # The argument before the session ID is the resume option.
    return command[command.index(session_id, 1) - 1] in resume_options


class HarnessResumeLocator(Protocol):
    """Find native resume commands in terminal process data."""

    def locate(self, windows: tuple[WindowInfo, ...]) -> tuple[LocatedSession, ...]:
        """Locate resumable sessions."""
        ...


class SessionTerminalState(Protocol):
    """Provide terminal data for resume discovery and liveness."""

    def windows(self) -> tuple[WindowInfo, ...]:
        """Return terminal windows."""
        ...

    def window_for_session(self, session_id: SessionId) -> WindowId | None:
        """Return the window for a session."""
        ...

    def window_is_live(
        self,
        session_id: SessionId,
        window_id: WindowId,
        windows: tuple[WindowInfo, ...],
    ) -> bool:
        """Return true if the session window is live."""
        ...


class SessionResumeRecorder(Protocol):
    """Record one confirmed or discovered resume launch."""

    def resumed(
        self,
        harness: HarnessName,
        session_id: SessionId,
        window_id: WindowId,
    ) -> None:
        """Record a session resume."""
        ...

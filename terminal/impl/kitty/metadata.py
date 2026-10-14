# Copyright (c) 2026 Zhambyl Yermagambet
"""Provide kitty terminal metadata."""

from typing import override

from terminal.contract import TerminalMetadata
from terminal.impl.kitty import match, remote as kitty_remote_api
from terminal.models.metadata import WindowTagRequest, WindowTagResponse
from terminal.models.values import TabId, WindowId, WindowInfo, WindowProcess
from terminal.processes import with_descendants

MATCH_OPTION = "--match"


def _tab_windows(tab: kitty_remote_api.KittyTab) -> list[WindowInfo]:
    windows = tab.windows or []
    return [_window_info(tab, window, position) for position, window in enumerate(windows)]


def window_processes(window: kitty_remote_api.KittyWindowInfo) -> tuple[WindowProcess, ...]:
    """Return the foreground processes that kitty reports for the window.

    The processes below them are not read here. A reader that asks which
    process a window hosts adds them with `terminal.processes.with_descendants`.

    Returns:
        The processes of the window.

    """
    return tuple(
        WindowProcess(process_id=process.pid, command=tuple(process.cmdline or ()))
        for process in window.foreground_processes or ()
    )


def _window_info(
    tab: kitty_remote_api.KittyTab,
    window: kitty_remote_api.KittyWindowInfo,
    position: int,
) -> WindowInfo:
    return WindowInfo(
        window_id=WindowId(str(window.id)),
        tab_id=TabId(str(tab.id)),
        tags=window.user_vars or {},
        columns=int(window.columns or 0),
        lines=int(window.lines or 0),
        is_first_in_tab=position == 0,
        tab_is_active=bool(tab.is_active),
        tab_is_focused=bool(tab.is_focused),
        is_active_in_tab=bool(window.is_active),
        processes=window_processes(window),
    )


class KittyMetadata(TerminalMetadata):
    """Provide kitty terminal metadata operations."""

    def __init__(self, kitty_remote: kitty_remote_api.KittyRemote) -> None:
        """Initialize the object."""
        self.kitty_remote = kitty_remote
        self._last_windows: tuple[WindowInfo, ...] = ()

    def windows(self) -> tuple[WindowInfo, ...]:
        """Return the known terminal windows.

        Returns:
            The known terminal windows.

        """
        tree = self.kitty_remote.ls()
        if tree is None:
            return self._last_windows
        found = []
        for operating_system_window in tree:
            for tab in operating_system_window.tabs or []:
                found.extend(_tab_windows(tab))
        self._last_windows = tuple(found)
        return self._last_windows

    @override
    def with_descendants(self, windows: tuple[WindowInfo, ...]) -> tuple[WindowInfo, ...]:
        """Add the processes below the foreground processes that kitty reports.

        Returns:
            The windows with every process that they host.

        """
        return with_descendants(windows)

    def last_windows(self) -> tuple[WindowInfo, ...]:
        """Return the windows of the last read, without a remote-control query.

        Returns:
            The windows that the last successful read found.

        """
        return self._last_windows

    def tag_window(self, window_tag_request: WindowTagRequest) -> WindowTagResponse:
        """Set tags on a window.

        Returns:
            The tag update result with a reason on failure.

        """
        assignments = [f"{tag_name}={tag_content}" for tag_name, tag_content in window_tag_request.tags.items()]
        succeeded = not self.kitty_remote.run(
            "set-user-vars",
            MATCH_OPTION,
            match.window(window_tag_request.window_id),
            *assignments,
        )
        return WindowTagResponse(succeeded, None if succeeded else "terminal window tagging failed")

    @override
    def current_window_id(self) -> WindowId | None:
        """Return the current window identifier.

        Returns:
            The current window identifier.

        """
        found = kitty_remote_api.current_window_id()
        return WindowId(found) if found else None

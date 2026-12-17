# Copyright (c) 2026 Zhambyl Yermagambet
"""Provide kitty state queries."""

from time import monotonic
from typing import Protocol

from pydantic import TypeAdapter, ValidationError

from terminal.impl.kitty import match
from terminal.impl.kitty.remote_commands import GetTextRcPayload, KittyRcPayload, KittyRcResponse, LsRcPayload
from terminal.impl.kitty.remote_constants import KITTEN_QUERY_TIMEOUT_SECONDS
from terminal.impl.kitty.remote_socket import KittySocketOperations
from terminal.impl.kitty.remote_tree import KittyOSWindow
from terminal.models.values import WindowId

# One validator for each `ls`. To make a validator takes longer than to read a small tree.
_WINDOW_TREE = TypeAdapter(list[KittyOSWindow])


class _KittyQueryClient(Protocol):
    def raw(
        self,
        command_name: str,
        payload: KittyRcPayload,
        *,
        want_response: bool = False,
        timeout: float = ...,
    ) -> KittyRcResponse | bool | None:
        """Run a raw socket command."""

    def capture(self, *args: str, timeout: float = KITTEN_QUERY_TIMEOUT_SECONDS) -> str | None:
        """Run a kitten command and capture its text result."""

    def ls(self) -> list[KittyOSWindow] | None:
        """Return the kitty operating-system window tree."""
        ...


def _query(client: _KittyQueryClient, command: str, payload: KittyRcPayload, *arguments: str) -> str | None:
    # Both methods use the same terminal. Give the command only the time
    # left after the socket read. A timeout ends the query.
    deadline = monotonic() + KITTEN_QUERY_TIMEOUT_SECONDS
    response = client.raw(command, payload, want_response=True, timeout=KITTEN_QUERY_TIMEOUT_SECONDS)
    if isinstance(response, KittyRcResponse) and response.ok and response.response_text is not None:
        return response.response_text
    remaining = deadline - monotonic()
    if remaining <= 0:
        return None
    return client.capture(command, *arguments, timeout=remaining)


class KittyQueryOperations(KittySocketOperations):
    """Provide kitty state queries."""

    def ls(self: _KittyQueryClient) -> list[KittyOSWindow] | None:
        """Return the kitty operating-system window tree.

        Returns:
            The kitty operating-system window tree.

        """
        output = _query(self, "ls", LsRcPayload())
        if output is None:
            return None
        try:
            return _WINDOW_TREE.validate_json(output)
        except ValidationError:
            return None

    def read_text(
        self: _KittyQueryClient,
        window_id: WindowId,
        extent: str = "screen",
        *,
        ansi: bool = False,
    ) -> str | None:
        """Read text from a kitty window.

        Returns:
            The text, or None if the read failed.

        """
        target = match.window(window_id)
        payload = GetTextRcPayload(match=target, extent=extent, ansi=ansi)
        arguments = ["--match", target, "--extent", extent]
        if ansi:
            arguments.append("--ansi")
        return _query(self, "get-text", payload, *arguments)

    def app_focused(self: _KittyQueryClient, tree: list[KittyOSWindow] | None = None) -> bool:
        """Return true when any kitty OS window is focused.

        This is the gate for a launch's `--keep-focus`: kitty's keep-focus
            restore path raises the OS window whenever no kitty window is
            focused, which on macOS activates kitty over the user's current
            app — the dashboard web-launch focus steal. `tree` reuses an `ls`
            the caller already paid for. False on an `ls` failure: a focus
            probe must degrade toward not stealing.

        Returns:
            True when kitty is the frontmost application.

        """
        windows = tree
        if windows is None:
            try:
                windows = self.ls()
            except Exception:  # noqa: BLE001 - A focus probe must never raise into a launch.
                return False
        return any(os_window.is_focused for os_window in windows or ())

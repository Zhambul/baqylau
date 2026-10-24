# Copyright (c) 2026 Zhambyl Yermagambet
"""Receive the scoreboard terminals of a session in the mirror pane process.

The scoreboard window runs `terminal_scoreboard.py`. That small program
connects to the socket of the mirror pane process of its session, and sends
its terminal on the connection (SCM_RIGHTS). The mirror process then paints
the scoreboard on that terminal from its model. Thus a session has one model
and one daemon stream, and its scoreboard window does not use a full pane
process: a full scoreboard pane used about 25 MB.

The process has no thread. The socket and each connection send SIGIO to the
process (O_ASYNC and F_SETOWN): for a connect, for data, and for the end of a
connection. Measured on macOS: the signal also comes while the process waits
in the read of its stream. The pane then reads each connection with no wait.

The scoreboard program sends one byte when its terminal changes its size, and
the pane paints the whole scoreboard again. The end of a connection, or a
write error, removes the screen.
"""

from __future__ import annotations

import contextlib
import fcntl
import io
import os
import pathlib
import socket
from typing import TYPE_CHECKING, BinaryIO, Protocol

import _pane_screen
import _pane_signals

if TYPE_CHECKING:
    from collections.abc import Callable

    import _model_terminal

# The first byte of a connection comes with its terminal. Each later byte is a resize.
READ_BYTES = 64
LISTEN_BACKLOG = 4
# The kind of the scoreboard in its extension section requests.
SCOREBOARD_KIND = "scoreboard"
# The shortest alarm of a scoreboard tick. A zero alarm is no alarm.
MINIMUM_TICK_SECONDS = 0.1


class Sections(Protocol):
    """Give the extension sections of one view."""

    def current(self, width: int) -> _model_terminal.PaneSectionsReply:
        """Return the sections for the width."""
        ...

    def refresh_in(self) -> float:
        """Return the seconds until the sections are old."""
        ...


# Make the sections of one view kind: the mirror, or one scoreboard screen.
type SectionsFactory = Callable[[str], Sections]
# Build a picture of the scoreboard from the sections of its screen, at a width.
type ScoreboardPicture = Callable[[Sections, int], _pane_screen.Picture]


class Screen:
    """One scoreboard terminal: its connection, its sections, and the picture that it shows."""

    def __init__(self, connection: socket.socket, sections: Sections) -> None:
        """Keep a new connection, which sends its terminal next."""
        self.connection = connection
        self.sections = sections
        self.terminal: BinaryIO | None = None
        self.written = _pane_screen.NOTHING
        self.due = False

    def read(self) -> bool:
        """Read what the connection sent: its terminal, or a resize.

        Either makes the next paint paint the whole picture.

        Returns:
            False at the end of the connection.

        """
        while True:
            try:
                message, descriptors, _flags, _address = socket.recv_fds(self.connection, READ_BYTES, 1)
            except BlockingIOError:
                return True
            except OSError:
                return False
            if not message and not descriptors:
                return False
            for descriptor in descriptors:
                self.take(descriptor)
            self.written = _pane_screen.NOTHING
            self.due = True

    def take(self, descriptor: int) -> None:
        """Keep the first terminal of the connection, and close each other descriptor.

        The pane reads no key, so the terminal does not show the keys that a
        person types (`_pane_signals.quiet_input`).
        """
        if self.terminal is not None:
            os.close(descriptor)
            return
        # A signal can stop a write to the terminal part way, and the buffer writes the rest.
        self.terminal = io.BufferedWriter(io.FileIO(descriptor, "w"))
        _pane_signals.quiet_input(self.terminal)

    def paint(self, picture: ScoreboardPicture) -> None:
        """Write the rows of the picture that the terminal does not show."""
        if self.terminal is None:
            return
        size = _size(self.terminal)
        shown = picture(self.sections, size.columns)
        text, written = _pane_screen.update(self.written, shown, size)
        self.written = written
        if text:
            self.terminal.write(text.encode())
            self.terminal.flush()

    def close(self) -> None:
        """Close the connection and the terminal."""
        self.connection.close()
        if self.terminal is not None:
            with contextlib.suppress(OSError):
                self.terminal.close()


class Scoreboards:
    """Keep the socket of the session, and the scoreboard screens that it got."""

    def __init__(self, sections: SectionsFactory) -> None:
        """Keep the factory that makes the sections of a view kind, for each new screen."""
        self._sections = sections
        self._listener: socket.socket | None = None
        self.screens: list[Screen] = []

    def listen(self, path: str) -> None:
        """Get scoreboard terminals on the socket path.

        Only the pane that holds the lock of the session listens. Thus a
        socket file at the path is from a pane that is gone. A pane that
        cannot listen paints no scoreboard, and the scoreboard program stops
        with a message.
        """
        pathlib.Path(path).unlink(missing_ok=True)
        listener = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        try:
            listener.bind(path)
        except OSError:
            listener.close()
            return
        listener.listen(LISTEN_BACKLOG)
        _signal_on_input(listener)
        self._listener = listener

    def receive(self) -> None:
        """Accept each new connection, and read each connection.

        The end of a connection removes its screen.
        """
        if self._listener is not None:
            for connection in _accepted(self._listener):
                self.screens.append(Screen(connection, self._sections(SCOREBOARD_KIND)))
        for screen in tuple(self.screens):
            if not screen.read():
                self._drop(screen)

    def tick(self) -> None:
        """Paint each screen at the next paint."""
        for screen in self.screens:
            screen.due = True

    def paint(self, picture: ScoreboardPicture) -> bool:
        """Paint each screen that is due. A write error removes the screen.

        Returns:
            True if the pane painted a screen.

        """
        due = [screen for screen in self.screens if screen.due and screen.terminal is not None]
        for screen in due:
            screen.due = False
            try:
                screen.paint(picture)
            except OSError:
                self._drop(screen)
        return bool(due)

    def next_tick(self, clock: float | None) -> float:
        """Return the seconds until a scoreboard can show another picture without a frame.

        Then its clock shows another time (`clock`, None when the clock does
        not run), or its sections are old. The mirror paints only for a frame,
        a resize or a click, so with no scoreboard the pane has no tick.

        Returns:
            The seconds, or zero for no tick.

        """
        if not self.screens:
            return 0
        delay = min(screen.sections.refresh_in() for screen in self.screens)
        if clock is not None:
            delay = min(delay, clock)
        return max(delay, MINIMUM_TICK_SECONDS)

    def _drop(self, screen: Screen) -> None:
        self.screens.remove(screen)
        screen.close()


def _accepted(listener: socket.socket) -> list[socket.socket]:
    """Accept each connection that waits, with no wait.

    Returns:
        The new connections.

    """
    connections: list[socket.socket] = []
    while True:
        try:
            connection, _address = listener.accept()
        except OSError:
            return connections
        _signal_on_input(connection)
        connections.append(connection)


def _signal_on_input(connection: socket.socket) -> None:
    """Make the socket send SIGIO to this process when it can read, and never wait in a read."""
    connection.setblocking(False)  # noqa: FBT003 -- The socket method takes one positional flag.
    fcntl.fcntl(connection, fcntl.F_SETOWN, os.getpid())
    flags = fcntl.fcntl(connection, fcntl.F_GETFL)
    fcntl.fcntl(connection, fcntl.F_SETFL, flags | os.O_ASYNC)


def _size(terminal: BinaryIO) -> os.terminal_size:
    """Return the size of the terminal, with at least one column and one line.

    Returns:
        The columns and the lines of the terminal.

    """
    columns, lines = os.get_terminal_size(terminal.fileno())
    return os.terminal_size((max(columns, 1), max(lines, 1)))

# Copyright (c) 2026 Zhambyl Yermagambet
"""Build commands for terminal pane clients."""

import sys
from types import MappingProxyType

from core import clients
from domain.ids import SessionId

PANE_CLIENT = "terminal_pane.py"
# The scoreboard window runs this small program. It sends its terminal to the
# mirror pane process of the session, and that process paints the scoreboard.
SCOREBOARD_CLIENT = "terminal_scoreboard.py"
# The scoreboard client imports only the standard library: -S does not import
# `site`, and -I does not read the Python environment values.
SCOREBOARD_INTERPRETER_FLAGS = ("-I", "-S")
# `MallocLargeCache=0` tells the macOS allocator (libmalloc) not to keep freed
# large blocks for a next allocation. It is not in the documentation, and other
# systems ignore it. Measured: a long-lived mirror used 95 MB, and a new mirror
# of the same session 33 MB; vmmap showed 35 MB of `MALLOC_LARGE (empty)`. Two
# freed 17 MB blocks stayed in the footprint of a process (39 MB), and with this
# value the process went back to 5 MB. `malloc_zone_pressure_relief` freed 0 bytes.
MIRROR_ENVIRONMENT = MappingProxyType({"MallocLargeCache": "0"})


def mirror_command(session_id: SessionId) -> tuple[str, ...]:
    """Return the command of the mirror pane, which also paints the scoreboard.

    Returns:
        The pane command.

    """
    return clients.command(PANE_CLIENT, session_id)


def scoreboard_command(session_id: SessionId) -> tuple[str, ...]:
    """Return the command of the scoreboard window.

    The scoreboard client does not read the daemon, so it gets no daemon address.

    Returns:
        The scoreboard command.

    """
    return (sys.executable, *SCOREBOARD_INTERPRETER_FLAGS, clients.path(SCOREBOARD_CLIENT), session_id)

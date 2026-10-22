# Copyright (c) 2026 Zhambyl Yermagambet
"""Start a new session whose pane thread waits before it tags the session window."""

from __future__ import annotations

import threading
from dataclasses import dataclass, replace
from unittest.mock import Mock

from domain import actor_state, ids, lifecycle, messaging
from harness.impl.codex.plugin import plugin as codex_plugin
from harness.models.session import Session
from terminal import adapter, tabs
from terminal.models import values
from terminal.panes import reaction, reaction_thread
from tests import fake_terminal, foundation_test_events

SESSION = ids.SessionId("session-new")
LEAD = ids.ActorId("session-new:lead")
WINDOW = "1"
CLI_PROCESS_ID = 4242
PANE_WIDTH_PERCENT = 30
WAIT_SECONDS = 5


class Sessions:
    """Find the one session row of the case."""

    def __init__(self) -> None:
        """Keep a session row that names the window and the CLI."""
        self.row = Session(
            SESSION, LEAD, "/work/session-new.jsonl", "/work",
            terminal_window_id=ids.WindowId(WINDOW), harness_process_id=CLI_PROCESS_ID, plugin=codex_plugin,
        )

    def find(self, session_id: ids.SessionId) -> Session | None:
        """Return the row of the case session.

        Returns:
            The row, or None for another session.

        """
        return self.row if session_id == SESSION else None


class HeldWidths:
    """Hold the pane thread before it tags the window, until the case releases it."""

    def __init__(self) -> None:
        """Create the hold and release signals."""
        self.reached = threading.Event()
        self.released = threading.Event()

    def width_percent(self, _working_directory: str) -> int:
        """Wait for the release, then return the pane width.

        Returns:
            The pane width in percent.

        """
        self.reached.set()
        self.released.wait(WAIT_SECONDS)
        return PANE_WIDTH_PERCENT


@dataclass(frozen=True)
class HeldPaneCase:
    """Keep the terminal, the painter, and the held pane thread of one new session."""

    terminal: fake_terminal.FakeTerminal
    painter: tabs.TabColorPainter
    panes: reaction_thread.PaneReactionThread
    widths: HeldWidths

    @classmethod
    def started(cls) -> HeldPaneCase:
        """Queue the start of the session for the pane thread, which then waits.

        Returns:
            The case before the pane thread tags the window.

        """
        terminal = fake_terminal.FakeTerminal([_hosting_window()])
        terminal_adapter = adapter.TerminalAdapter(terminal.plugin(), Sessions())
        widths = HeldWidths()
        painter = tabs.TabColorPainter(terminal_adapter, Sessions())
        panes = reaction_thread.PaneReactionThread(
            reaction.PaneCanonicalEventReaction(terminal_adapter, Sessions(), widths, painter), Mock(),
        )
        panes.react(replace(foundation_test_events.session_started_event(), session_id=SESSION))
        return cls(terminal, painter, panes, widths)

    def release(self) -> None:
        """Let the pane thread tag the window, and wait until it stops."""
        self.widths.released.set()
        self.panes.close()

    def paint_idle_lead(self) -> None:
        """Report one change of the idle lead to the painter, as the engine does after its drain."""
        idle = actor_state.ActorFacts(
            SESSION, LEAD, messaging.ActorRole.LEAD, "lead", lifecycle.LifecycleState.RUNNING,
            status=actor_state.ActorStatus.IDLE,
        )
        self.painter.applied(SESSION, (idle,))

    def painted_windows(self) -> list[str]:
        """Return the windows that the painter painted.

        Returns:
            The window identifiers in paint order.

        """
        return [str(window_id) for window_id, _appearance in self.terminal.painted]


def _hosting_window() -> values.WindowInfo:
    process = values.WindowProcess(CLI_PROCESS_ID, (codex_plugin.harness_info.cli_process_name,))
    return replace(fake_terminal.window(1), processes=(process,))

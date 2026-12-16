# Copyright (c) 2026 Zhambyl Yermagambet
"""The one finish signal every session has, wrapped or not: the CLI process died."""

from __future__ import annotations

import time
from typing import TYPE_CHECKING

from core.process import process_alive, process_is_alive
from domain.ids import RawEventId
from harness.contract import (
    HarnessRawEventSource,
    TerminalWindows,
    terminal_window_session,
)
from harness.models.directives import ProcessExit, ProcessExitState
from harness.models.raw_events import (
    LIVENESS_SOURCE_TYPE,
    RESUME_LIVENESS_SOURCE_TYPE,
    RawEvent,
)
from repository.mapper.documents import encode_document

if TYPE_CHECKING:
    from harness.models.session import (
        Session,
    )


class ProcessProbe:
    """The per-tick liveness check, kept cheap.

    The `ps` name check exists only to catch a pid recorded before a daemon
    restart and reused while nobody was watching. Reuse requires a death this
    probe would have seen, so the name is confirmed ONCE per source identity
    and every later probe reads the process status. A zombie has exited even
    when its parent has not yet collected its exit code. Before this memory existed the
    check was a `ps` SUBPROCESS per unfinished session per 0.25 s tick, and on
    macOS every fork stalls the whole process on its malloc locks — measured as
    0.3-1 s of latency on every HTTP request the daemon served. The memory
    lives here, on the interpreter, because the sources themselves are rebuilt
    every tick.
    """

    def __init__(self) -> None:
        """Initialize the object."""
        self._verified: set[str] = set()
        self._terminal_owners: dict[str, tuple[str, TerminalWindows]] = {}
        # The processes whose exit sends a kernel notice (the engine sets them
        # on each source pass), and the identities found alive since the last
        # exit notice.
        self.exit_watched: frozenset[int] = frozenset()
        self._alive: set[str] = set()

    def alive(self, identity: str, process_id: int, process_name: str) -> bool:
        """Tell if the process of a source identity runs.

        A process that was alive and whose exit sends a kernel notice is not
        read again until an exit notice comes (`exited`). Before, each source
        pass read the process status of each running session, and on a busy
        daemon this read was about 10% of the engine time.

        Returns:
            True while the process runs.

        """
        if identity in self._alive:
            return True
        if identity in self._verified:
            running = process_is_alive(process_id)
            if not running:
                self._verified.discard(identity)
        else:
            running = process_alive(process_id, process_name)
            if running:
                self._verified.add(identity)
        if running and process_id in self.exit_watched:
            self._alive.add(identity)
        return running

    def exited(self) -> None:
        """Read each process again after a kernel notice that a watched process exited."""
        self._alive.clear()

    def terminal_reassigned(self, identity: str, owner: str | None, terminal_windows: TerminalWindows) -> bool:
        """Confirm one changed terminal owner on two consecutive terminal reads.

        The interpreter keeps one read of the windows for up to one second,
        and many source passes use it. The tag in that read can be old, so a
        second pass with the same read confirms nothing. The sampler gives the
        same tuple until it reads again, so the identity of the tuple names
        the read.

        Returns:
            True when the stated condition is met; otherwise, false.

        """
        seen = self._terminal_owners.get(identity)
        if owner is None:
            self._terminal_owners.pop(identity, None)
            return False
        if seen is not None and seen[1] is terminal_windows:
            return False
        if seen is not None and seen[0] == owner:
            self._terminal_owners.pop(identity)
            return True
        self._terminal_owners[identity] = owner, terminal_windows
        return False


class SessionLivenessSource(HarnessRawEventSource):
    """Represent session liveness source.

    Built by the interpreter for every unfinished session. Emits ONE raw
        event when the CLI process is gone — the one finish signal every session
        has, wrapped or not.

        Position encoding: a latch — `exited` means the exit was already recorded.
    """

    def __init__(
        self,
        session: Session,
        process_probe: ProcessProbe,
        terminal_windows: TerminalWindows = (),
        running_sessions: tuple[Session, ...] = (),
    ) -> None:
        """Initialize the object.

        `running_sessions` are the sessions without a finish, newest first. They
        tell which session of a window keeps it.

        Raises:
            ValueError: If an input value is not valid.

        """
        if session.harness_process_id is None:
            # Never swallowed: the failure lands in the source-construction
            # audit every tick until the pid arrives.
            message = f"session has no harness process id: {session.session_id}"
            raise ValueError(message)
        if session.plugin is None:
            # The same guarantee, for the same reason. `Session.plugin` is
            # attachment rather than identity — a recorder process leaves it
            # None — and this source reads the harness name and its process
            # name off it on every tick. Constructing one from a detached
            # session was already an AttributeError at the first read; it is
            # now a named failure at the point the mistake is made.
            message = f"session has no attached harness plugin: {session.session_id}"
            raise ValueError(message)
        self.session = session
        self.process_probe = process_probe
        self.terminal_windows = terminal_windows
        self._running_sessions = running_sessions
        # Held narrowed: the checks above are what make these safe, and
        # re-reading them off `self.session` below would discard that.
        self.plugin = session.plugin
        self.harness_process_id = session.harness_process_id
        identity_parts = (
            str(self.plugin.harness_info.name),
            "liveness",
            str(session.session_id),
            str(self.harness_process_id),
        )
        self.source_identity = ":".join(identity_parts)

    def read(self, after_position: str | None) -> tuple[RawEvent, ...]:
        """Return read.

        Returns:
            Read.

        """
        if after_position in {"exited", "displaced"}:
            return ()
        terminal_owner = None if self.plugin.harness_info.reports_terminal_detach else self._terminal_owner()
        if self.process_probe.terminal_reassigned(
            self.source_identity,
            terminal_owner,
            self.terminal_windows,
        ):
            return (self._finish_event(ProcessExitState.DISPLACED),)
        if self.process_probe.alive(
            self.source_identity,
            self.harness_process_id,
            self.plugin.harness_info.cli_process_name,
        ):
            return ()
        return (self._finish_event(ProcessExitState.EXITED),)

    def _terminal_owner(self) -> str | None:
        tagged = self._tagged_window()
        if tagged is None:
            return None
        owner, process_ids = tagged
        if owner == str(self.session.session_id) or self.harness_process_id not in process_ids:
            return None
        return None if self._keeps_window(owner, process_ids) else owner

    def _tagged_window(self) -> tuple[str, frozenset[int | None]] | None:
        """Read the session tag and the processes of this session's window.

        Returns:
            The tag and the process ids, or None when the window has no tag.

        """
        if self.session.terminal_window_id is None:
            return None
        window_id = str(self.session.terminal_window_id)
        for window in self.terminal_windows:
            owner = terminal_window_session(window)
            if owner and str(window.window_id) == window_id:
                return owner, frozenset(process.process_id for process in window.processes)
        return None

    def _keeps_window(self, owner: str, process_ids: frozenset[int | None]) -> bool:
        """Tell if this session keeps a window that the tag gives to another running session.

        The pane thread writes the tag of a new session later, so the result
        must not depend on the tag. When one CLI changed its session, for
        example with `/clear`, the newer session keeps the window. A CLI that the
        owner runs from one of its tools is a descendant in the owner's window,
        so the owner does not displace it. A tag of a session that does not
        run gives the window to no session: `/new` ends the old session before
        the pane thread tags the window again (live e2e: the new session
        finished 0.5 s after its start).

        Returns:
            True when this session keeps the window.

        """
        # The running sessions are newest first.
        order = [str(session.session_id) for session in self._running_sessions]
        if owner not in order:
            return True
        tagged_session = self._running_sessions[order.index(owner)]
        # A session can move to another window before the old tag is cleared.
        if tagged_session.terminal_window_id and tagged_session.terminal_window_id != self.session.terminal_window_id:
            return True
        owner_process_id = tagged_session.harness_process_id
        if owner_process_id is None:
            return False
        if owner_process_id != self.harness_process_id:
            return owner_process_id in process_ids
        mine = str(self.session.session_id)
        return mine in order and order.index(mine) < order.index(owner)

    def _finish_event(self, process_exit_state: ProcessExitState) -> RawEvent:
        return RawEvent(
            raw_event_id=RawEventId(self.source_identity),
            harness=self.plugin.harness_info.name,
            source_type=LIVENESS_SOURCE_TYPE,
            source_name=f"process:{self.harness_process_id}",
            source_position=process_exit_state,
            session_id=self.session.session_id,
            actor_id=self.session.lead_actor_id,
            parent_actor_id=None,
            observed_at=time.time(),
            encoding="json",
            payload=encode_document(
                ProcessExit(process_id=self.harness_process_id, state=process_exit_state),
            ),
            source_identity=self.source_identity,
            terminal_window_id=self.session.terminal_window_id,
        )


class SessionWindowLivenessSource(HarnessRawEventSource):
    """Use the terminal window when a resumed CLI sends no process hook."""

    def __init__(
        self,
        session: Session,
        terminal_windows: TerminalWindows,
    ) -> None:
        """Initialize the object.

        Raises:
            ValueError: If an input value is not valid.

        """
        if session.terminal_window_id is None:
            message = f"session has no terminal window: {session.session_id}"
            raise ValueError(message)
        if session.plugin is None:
            message = f"session has no attached harness plugin: {session.session_id}"
            raise ValueError(message)
        self.session = session
        self.plugin = session.plugin
        self.terminal_windows = terminal_windows
        identity_parts = (
            str(self.plugin.harness_info.name),
            "resume-liveness",
            str(session.session_id),
            str(session.terminal_window_id),
        )
        self.source_identity = ":".join(identity_parts)

    def read(self, after_position: str | None) -> tuple[RawEvent, ...]:
        """Return read.

        Returns:
            Read.

        """
        if after_position == "exited":
            return ()
        window_id = self.session.terminal_window_id
        window = next(
            (
                terminal_window
                for terminal_window in self.terminal_windows
                if str(terminal_window.window_id) == str(window_id)
            ),
            None,
        )
        if window is not None:
            owner = terminal_window_session(window)
            if owner == str(self.session.session_id):
                return ()
            # A newly opened terminal exists before the login shell has
            # necessarily exec'd the harness and before its first hook can tag
            # the window.  That is a starting run, not a closed one.  Keep
            # waiting while the window is unassigned; if startup really dies,
            # terminal metadata drops the exited window on the next scan.
            if not owner:
                return ()
        terminal_window_id = self.session.terminal_window_id
        return (
            RawEvent(
                raw_event_id=RawEventId(self.source_identity),
                harness=self.plugin.harness_info.name,
                source_type=RESUME_LIVENESS_SOURCE_TYPE,
                source_name=f"window:{terminal_window_id}",
                source_position="exited",
                session_id=self.session.session_id,
                actor_id=self.session.lead_actor_id,
                parent_actor_id=None,
                observed_at=time.time(),
                encoding="json",
                payload=encode_document(ProcessExit(process_id=None, state=ProcessExitState.EXITED)),
                source_identity=self.source_identity,
                terminal_window_id=self.session.terminal_window_id,
            ),
        )

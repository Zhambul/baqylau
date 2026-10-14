# Copyright (c) 2026 Zhambyl Yermagambet
"""One session rename operation for controls and observed title facts."""

from __future__ import annotations

from typing import TYPE_CHECKING

from domain.event_session import SessionTitleChanged
from engine.sessiondata import session_titles
from harness.contract import CanonicalEventReaction
from harness.models.controls import (
    ControlAcknowledgement,
    ControlContext,
    ControlResult,
    MessageDeliveryResult,
    RenameSession,
)
from naming.errors import InvalidRenameResultError, TerminalRenameError

if TYPE_CHECKING:
    from domain.event_base import CanonicalEvent, EventPayload
    from domain.ids import SessionId, WindowId
    from harness.contract import HarnessController
    from repository.contract.session_data_protocols import SessionDataAggregateRead
    from terminal.adapter import TerminalAdapter


class SessionRenamer(CanonicalEventReaction):
    """Apply a harness rename and keep its live terminal tab in agreement.

    A control uses `rename` because it knows the requested title. A native or
    automatic title source uses the same tab operation through `react`.
    """

    def __init__(self, terminal_adapter: TerminalAdapter, session_data: SessionDataAggregateRead) -> None:
        """Create a renamer with the terminal adapter and the session read model."""
        self._terminal = terminal_adapter
        self._session_data = session_data
        # The window and the title of the last tab rename that succeeded.
        self._applied: dict[SessionId, tuple[WindowId | None, str]] = {}

    def rename(
        self,
        controller: HarnessController,
        rename_session: RenameSession,
        control_context: ControlContext,
    ) -> ControlResult:
        """Apply a rename through the harness and terminal.

        Returns:
            The control result.

        Raises:
            InvalidRenameResultError: If a rename result is not valid.

        """
        outcome = controller.execute(rename_session, control_context)
        if isinstance(outcome, MessageDeliveryResult):
            raise InvalidRenameResultError
        if outcome.status != ControlAcknowledgement.ACKNOWLEDGED:
            return outcome
        terminal_outcome = self._terminal.rename_session_tab(
            rename_session.session_id,
            rename_session.name,
        )
        if terminal_outcome.succeeded:
            return outcome
        return ControlResult(
            rename_session.request_id,
            ControlAcknowledgement.INDETERMINATE,
            terminal_outcome.reason or "terminal title was not changed",
        )

    def react(self, canonical_event: CanonicalEvent[EventPayload]) -> None:
        """Apply an observed session title to the terminal tab.

        The reaction runs before the read model applies the event, so the
        title is the reported title with this event: a custom title keeps its
        precedence over a later automatic title. A harness can report the same
        title again. The tab changes only when it does not show that title yet:
        the renamer did not apply it, its rename failed, or the session moved
        to a new window.

        Raises:
            TerminalRenameError: If a terminal rename fails.

        """
        payload = canonical_event.payload
        if not isinstance(payload, SessionTitleChanged):
            return
        session_id = canonical_event.session_id
        title = self._reported_title(session_id, payload)
        tab = (self._terminal.shown_window(session_id), title)
        if self._applied.get(session_id) == tab:
            return
        self._applied.pop(session_id, None)
        outcome = self._terminal.rename_session_tab(session_id, title)
        if not outcome.succeeded:
            raise TerminalRenameError(outcome.reason)
        self._applied[session_id] = tab

    def _reported_title(self, session_id: SessionId, title_changed: SessionTitleChanged) -> str:
        stored = self._session_data.read(session_id)
        if stored is None:
            return title_changed.title
        return session_titles.reported_title(session_titles.titled(stored.session, title_changed)) or ""

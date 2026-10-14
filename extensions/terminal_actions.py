# Copyright (c) 2026 Zhambyl Yermagambet
"""Find the action of a view that the host presents; the client names only its ID."""

from __future__ import annotations

from typing import TYPE_CHECKING

from extensions.terminal_presentation import present_view
from extensions.terminal_views import TerminalViewNotFoundError

if TYPE_CHECKING:
    from baqylau_extension_api.terminal.models import TerminalAction

    from extensions.presentation_snapshots import PresentationSnapshots
    from extensions.registry_package import RegistryPackage
    from extensions.terminal_presentation import ViewSelection


class TerminalActionChangedError(RuntimeError):
    """Report that the state of an action changed after the client showed the action."""


def presented_action(
    packages: tuple[RegistryPackage, ...], snapshots: PresentationSnapshots, selection: ViewSelection,
    action_id: str, shown_revision: str | None = None,
) -> TerminalAction:
    """Present the view again at the same focus and size, and find one of its actions.

    An action expects the state that its view shows. So when the client names
    the state revision that it showed, a view that now has a different state
    refuses the action. A client that names no revision gets the action of
    the new view.

    Returns:
        The action with its registered command, arguments, and expected state revision.

    Raises:
        TerminalViewNotFoundError: If the view or the action is not presented now.
        TerminalActionChangedError: If the state of the action is not the state that the client showed.

    """
    view = present_view(packages, snapshots, selection)
    action = next((entry for entry in view.actions if entry.action_id == action_id), None)
    if action is None:
        message = "the presented view has no such action"
        raise TerminalViewNotFoundError(message)
    if shown_revision is not None and action.expected_state_revision != shown_revision:
        message = "the view changed after the pane showed it; check the view and try again"
        raise TerminalActionChangedError(message)
    return action

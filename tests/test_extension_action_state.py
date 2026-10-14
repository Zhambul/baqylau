# Copyright (c) 2026 Zhambyl Yermagambet
"""Refuse a pane action when the state of its view changed after the pane showed it."""

from __future__ import annotations

from dataclasses import dataclass, replace
from typing import cast

import pytest
from baqylau_extension_api.contracts.plugin import ExtensionCapabilities, ExtensionPlugin
from baqylau_extension_api.manifest.views import TerminalView as TerminalContribution
from baqylau_extension_api.models import documents, scopes
from baqylau_extension_api.terminal import blocks, models as terminal_models

from extensions import presentation_snapshots, registry_package, terminal_actions, terminal_presentation
from tests.extension_api import service_samples
from tests.extension_host import registry_fixture

OWNER = service_samples.ALPHA
SCOPE = scopes.SessionScope(session_id="session-one", actor_id="lead", harness="claude")
VIEW_ID = f"{OWNER}.workspace"
ACTION_ID = "push-branch"
VIEWPORT = terminal_models.TerminalViewport(columns=60, rows=24)


@dataclass
class Repository:
    """Keep the live state that the view reads; each commit makes a new state revision."""

    commits: int = 1

    @property
    def revision(self) -> str:
        """Name the current state.

        Returns:
            The state revision.

        """
        return f"state-{self.commits}"


@dataclass
class Presenter:
    """Show a push action that expects the current state."""

    repository: Repository

    def present(self, request: terminal_models.TerminalViewRequest) -> terminal_models.TerminalView:
        """Present the view of the current state.

        Returns:
            The view with one action.

        """
        schema = service_samples.manifest(OWNER).schemas[0].reference
        push = terminal_models.TerminalAction(
            action_id=ACTION_ID, command_id=f"{OWNER}.push", label="Push main to origin",
            arguments=documents.EncodedDocument(schema_ref=schema, json_text='"main"'),
            expected_state_revision=self.repository.revision,
        )
        head = blocks.StatusBlock(block_id="head", label=self.repository.revision, tone="text")
        return terminal_models.TerminalView(
            binding=request.binding, title="Git", blocks=(head,), actions=(push,),
        )


@dataclass(frozen=True)
class Plugin:
    """Give the package only its lifecycle and the presenter."""

    capabilities: ExtensionCapabilities


@dataclass
class Cursors:
    """Move the committed cursor with each commit, as a new record does."""

    repository: Repository

    def active_generation(self, _owner: str) -> str:
        """Name the active generation.

        Returns:
            The default generation.

        """
        return "default"

    def committed_cursor(self, _owner: str, _scope: object, _history_revision: str, _generation: str) -> int:
        """Return the cursor of the newest record.

        Returns:
            The commit count.

        """
        return self.repository.commits


def _package(repository: Repository) -> registry_package.RegistryPackage:
    base = registry_fixture.peer(OWNER)
    contributions = base.manifest.contributions.model_copy(update={"terminal": (
        TerminalContribution(view_id=VIEW_ID, title="Git", scopes=("session",), pane="git"),
    )})
    manifest = base.manifest.model_copy(update={"contributions": contributions})
    assert base.plugin is not None
    capabilities = ExtensionCapabilities(lifecycle=base.plugin.capabilities.lifecycle, terminal=Presenter(repository))
    return replace(base, manifest=manifest, plugin=cast("ExtensionPlugin", Plugin(capabilities)))


def _action(repository: Repository, shown_revision: str | None) -> terminal_models.TerminalAction:
    packages = (_package(repository),)
    cursors = Cursors(repository)
    snapshots = presentation_snapshots.PresentationSnapshots(cursors, cursors, registry_fixture.query_authority())
    selection = terminal_presentation.ViewSelection(OWNER, VIEW_ID, SCOPE, VIEWPORT)
    return terminal_actions.presented_action(packages, snapshots, selection, ACTION_ID, shown_revision)


def test_action_refuses_a_state_not_shown() -> None:
    """The agent commits after the paint, so a push of the shown state must not run on the new state."""
    repository = Repository()
    shown = _action(repository, None).expected_state_revision
    accepted = _action(repository, shown)
    repository.commits += 1

    assert accepted.expected_state_revision == shown
    with pytest.raises(terminal_actions.TerminalActionChangedError):
        _action(repository, shown)

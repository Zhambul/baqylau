# Copyright (c) 2026 Zhambyl Yermagambet
"""Group Codex child rollout paths by their parent session."""

from __future__ import annotations

from dataclasses import dataclass

from harness.impl.codex import ids_session_types
from harness.impl.codex.canonical.source_catalog import codex_session_id


@dataclass
class ChildRollouts:
    """Contain the child rollout paths below one session, at each depth."""

    ancestor_session_id: ids_session_types.CodexSessionId
    paths: tuple[str, ...]


@dataclass
class PendingRollout:
    """Contain one rollout that has no readable metadata yet."""

    path: str
    marker: tuple[int, int, int] | None = None


def updated_pending_rollouts(
    pending_rollouts: list[PendingRollout],
    removed_paths: frozenset[str],
    added_paths: frozenset[str],
) -> list[PendingRollout]:
    """Update pending rollout paths after a catalog scan.

    Returns:
        Retained pending entries followed by new entries for added paths.

    """
    updated = [pending for pending in pending_rollouts if pending.path not in removed_paths]
    updated.extend(PendingRollout(path) for path in added_paths)
    return updated


def child_rollout_groups(
    parent_by_path: dict[str, ids_session_types.CodexSessionId],
) -> list[ChildRollouts]:
    """Group each child path under each session above it in its parent chain.

    A child agent can start its own child. The rollout of that grandchild
    names the child as its parent, but it also works for the lead session
    above the child.

    Returns:
        Groups sorted by session identifier, with paths sorted within each group.

    """
    grouped_paths = _paths_by_ancestor(parent_by_path)
    return [
        ChildRollouts(ancestor_session_id, tuple(sorted(paths)))
        for ancestor_session_id, paths in sorted(grouped_paths.items())
    ]


def _paths_by_ancestor(
    parent_by_path: dict[str, ids_session_types.CodexSessionId],
) -> dict[ids_session_types.CodexSessionId, list[str]]:
    parent_by_thread = _parents_by_thread(parent_by_path)
    grouped_paths: dict[ids_session_types.CodexSessionId, list[str]] = {}
    for rollout_path, parent_session_id in parent_by_path.items():
        for ancestor in _ancestors(parent_session_id, parent_by_thread):
            grouped_paths.setdefault(ancestor, []).append(rollout_path)
    return grouped_paths


def _parents_by_thread(
    parent_by_path: dict[str, ids_session_types.CodexSessionId],
) -> dict[ids_session_types.CodexSessionId, ids_session_types.CodexSessionId]:
    return {codex_session_id(path): parent for path, parent in parent_by_path.items()}


def _ancestors(
    parent_session_id: ids_session_types.CodexSessionId,
    parent_by_thread: dict[ids_session_types.CodexSessionId, ids_session_types.CodexSessionId],
) -> list[ids_session_types.CodexSessionId]:
    ancestors = [parent_session_id]
    parent = parent_by_thread.get(parent_session_id)
    while parent is not None and parent not in ancestors:
        ancestors.append(parent)
        parent = parent_by_thread.get(parent)
    return ancestors

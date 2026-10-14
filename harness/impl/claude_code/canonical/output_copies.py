# Copyright (c) 2026 Zhambyl Yermagambet
"""Find the shells whose output copy a translated result makes old."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from domain import event_shell, ids as domain_ids, outcomes

if TYPE_CHECKING:
    from harness.models import raw_events


@dataclass(frozen=True)
class ShellKey:
    """Name one shell of one session."""

    session_id: domain_ids.SessionId
    shell_id: domain_ids.ShellId


@dataclass(frozen=True)
class ReportedOutputs:
    """Hold the shells whose whole output a result has, and the shells that went to the background."""

    reported: frozenset[ShellKey]
    backgrounded: frozenset[ShellKey]


def reported_outputs(translated: raw_events.TranslationResult) -> ReportedOutputs:
    """Return the shells whose whole output a result has, and the shells that went to the background.

    Returns:
        The reported shells and the backgrounded shells.

    """
    reported: set[ShellKey] = set()
    backgrounded: set[ShellKey] = set()
    for canonical in translated.canonical_events:
        payload = canonical.payload
        if isinstance(payload, event_shell.ShellBackgrounded):
            backgrounded.add(ShellKey(canonical.session_id, payload.shell_id))
        elif isinstance(payload, event_shell.ShellProgressed) and payload.mode == outcomes.OutputMode.REPLACE:
            reported.add(ShellKey(canonical.session_id, payload.shell_id))
    return ReportedOutputs(frozenset(reported), frozenset(backgrounded))

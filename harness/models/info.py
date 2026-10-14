# Copyright (c) 2026 Zhambyl Yermagambet
"""Everything about a harness that does not change while it runs."""

from __future__ import annotations

from dataclasses import dataclass

from domain.ids import HarnessName
from harness.models.catalog import ModelOption, RewindModeOption


@dataclass(frozen=True)
class HarnessInfo:
    """Everything about a harness that does not change while it runs.

    Built once, as a literal, in each plugin's descriptor. That is the whole
    constraint on what may live here: import-time purity forbids file I/O, so a
    fact that has to be READ (the account registry, the session's own slash
    commands) cannot be a field no matter how rarely it changes.
    """

    name: HarnessName
    display_name: str
    plugin_version: str
    canonical_version: int
    # The CLI executable's process name — how the hook process finds the CLI in
    # its own ancestry, and how the liveness check tells the CLI apart from a
    # reused pid.
    cli_process_name: str
    supports_attachments: bool = False
    default_for_launch: bool = False
    supports_accounts: bool = False
    # The harness creates a useful title after the first prompt. This is
    # separate from an interactive command that requests a new title.
    supports_native_initial_naming: bool = False
    supports_native_automatic_renaming: bool = False
    # Whether compaction yields readable context for people, rather than only
    # an opaque continuation item for the harness itself.
    supports_readable_compaction_context: bool = False
    # Whether a launch MUST carry a first message. True for a harness that
    # announces its session only once the first TURN begins — its session-start
    # raw event lands with the first prompt, never at startup. Launched with an
    # empty prompt such a CLI comes up, waits at its own input and tells us
    # nothing: the session exists in the terminal and NOWHERE here. So the launch
    # is declined by its launcher rather than leaving the
    # dashboard waiting for a session that cannot arrive. A harness whose
    # session-start raw event fires at startup leaves this False and launches bare.
    requires_initial_message: bool = False
    # Whether the harness itself tells when a terminal stops showing a session.
    # Then the session tag of the window does not end the session: one
    # OpenCode2 terminal shows its sessions as tabs, and a session in a tab
    # that is not shown goes on with its turn.
    reports_terminal_detach: bool = False
    models: tuple[ModelOption, ...] = ()
    rewind_modes: tuple[RewindModeOption, ...] = ()

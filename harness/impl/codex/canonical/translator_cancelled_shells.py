# Copyright (c) 2026 Zhambyl Yermagambet
"""Join the late completion of a stopped Codex command to its cancelled shell."""

from __future__ import annotations

from typing import TYPE_CHECKING

from domain.outcomes import Outcome
from harness.impl.codex.canonical.translator_identity import FinishedShellKey
from harness.impl.codex.canonical.translator_recovery import command_texts
from harness.impl.codex.ids_session import shell_id_from_codex_call

if TYPE_CHECKING:
    from collections.abc import Iterable, Set as AbstractSet

    from domain.ids import ShellId
    from harness.impl.codex.canonical.translator_identity import TurnExecCall
    from harness.impl.codex.canonical.translator_state_models import CommandCompletion


def cancelled_shell(
    command_completion: CommandCompletion,
    turn_calls: Iterable[TurnExecCall],
    finished_outcomes: AbstractSet[FinishedShellKey],
) -> ShellId | None:
    """Find the shell that a stop cancelled for the command of a late completion.

    A stop does not stop the process of a running command. Codex writes its
    item when the process ends, in the turn of the stopped call. The stop
    ended that shell, so the item does not start another shell.

    Returns:
        The cancelled shell of the same turn and command, or None.

    """
    texts = command_texts(command_completion.record.command)
    for turn_call in turn_calls:
        if turn_call.record.cmd not in texts:
            continue
        shell_id = shell_id_from_codex_call(turn_call.native_call_id)
        if FinishedShellKey(command_completion.source_key, shell_id, Outcome.CANCELLED) in finished_outcomes:
            return shell_id
    return None

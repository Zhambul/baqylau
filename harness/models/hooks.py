# Copyright (c) 2026 Zhambyl Yermagambet
"""One pushed hook delivery, in and out."""

from __future__ import annotations

from dataclasses import dataclass

from domain.ids import AccountId, WindowId
from harness.models.raw_events import RawEvent


@dataclass(frozen=True)
class ShellCapture:
    """One program whose calls an enabled package asks the harness to keep the own output of.

    A call whose first argument is a `skipped` word is not kept, because its output can show secrets.
    """

    program: str
    skipped: frozenset[str] = frozenset()


@dataclass(frozen=True)
class HarnessHookRequest:
    """What one hook shipped: the exact stdin bytes plus what it saw around itself.

    Two of these fields are the same fact at different stages, because a client
    observes and the daemon interprets: `client_process_id` is what the hook
    process reported about ITSELF, and `harness_process_id` is the CLI pid
    `HookGatewayService` resolves from it by walking the ancestry with the
    plugin's own process name. A plugin gateway reads the resolved one.
    """

    payload: bytes
    terminal_window_id: WindowId | None
    harness_process_id: int | None
    account_id: AccountId | None
    account_display_name: str | None
    launch_model: str | None = None
    launch_effort: str | None = None
    client_process_id: int | None = None
    shell_captures: tuple[ShellCapture, ...] = ()


@dataclass(frozen=True)
class HarnessHookResponse:
    """Represent harness hook response."""

    raw_events: tuple[RawEvent, ...]
    reply: bytes

# Copyright (c) 2026 Zhambyl Yermagambet
"""Canonical payloads for the own output of the captured calls of a shell command."""

from dataclasses import dataclass

from domain.content import Content
from domain.event_base import EventPayload
from domain.ids import ShellId
from domain.outcomes import OutputMode


@dataclass(frozen=True)
class ShellCallProgressed(EventPayload):
    """Record one ordered update of the own output of one captured call, before a pipe or a substitution takes it.

    `call_offset` is the index of the first character of the call's simple command in the shell's command.
    """

    shell_id: ShellId
    call_offset: int
    ordinal: int
    content: Content
    mode: OutputMode

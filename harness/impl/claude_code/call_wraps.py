# Copyright (c) 2026 Zhambyl Yermagambet
"""Wrap captured calls in a copy of their own output.

The wrap is `{ { <call>; } > >(tee -a <copy>) 2> >(tee -a <copy> >&2); }`:
the call's output still goes where it went, and the copy has it too. The
copies are on an inner group: zsh sends the output of a pipeline member that
has its own output redirect to both places (MULTIOS), so the outer group stays
the member, with no redirect.
"""

from __future__ import annotations

import shlex
from dataclasses import dataclass
from operator import attrgetter
from typing import TYPE_CHECKING

from harness.impl.claude_code.shell_calls import CapturedCall

if TYPE_CHECKING:
    from collections.abc import Sequence

OPENING = "{ { "


@dataclass(frozen=True)
class CallWrap:
    """One call, and the file that keeps the copy of its own output."""

    captured_call: CapturedCall
    path: str


@dataclass(frozen=True)
class _Insert:
    position: int
    text: str


def wrapped(command: str, wraps: Sequence[CallWrap]) -> str:
    """Wrap each call in a copy of its own output to its file.

    Returns:
        The command with the wraps; a nested call is wrapped inside its outer call.

    """
    # The inserts go in from the end, so that each position still points at the text that the command had.
    inserts = [insert for wrap in wraps for insert in _inserts(wrap)]
    for insert in sorted(inserts, key=attrgetter("position"), reverse=True):
        head = command[:insert.position]
        tail = command[insert.position:]
        command = f"{head}{insert.text}{tail}"
    return command


def _inserts(call_wrap: CallWrap) -> tuple[_Insert, ...]:
    quoted = shlex.quote(call_wrap.path)
    closing = f"; }} > >(tee -a {quoted}) 2> >(tee -a {quoted} >&2); }}"
    captured_call = call_wrap.captured_call
    return _Insert(captured_call.start, OPENING), _Insert(captured_call.end, closing)

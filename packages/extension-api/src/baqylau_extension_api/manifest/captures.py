# Copyright (c) 2026 Zhambyl Yermagambet
"""Declare the programs whose calls a package asks the host to keep the own output of."""

from typing import Annotated

from pydantic import Field

from baqylau_extension_api.models.base import WireModel

# A program name as the last part of a command's first word, such as `adapters`.
ProgramName = Annotated[str, Field(min_length=1, max_length=100, pattern=r"^[A-Za-z0-9][A-Za-z0-9._+-]*$")]
# One word with no white space and no control characters, such as `vault`.
SkippedWord = Annotated[str, Field(min_length=1, max_length=100, pattern=r"^[^\s\x00-\x1f\x7f]+$")]


class ShellCapture(WireModel):
    """Ask the host to keep the output of each call of one program, before a pipe or a substitution takes it.

    The host keeps the output only where it may change a command: today, a Claude Code foreground command in the
    mode in which Claude Code allows each call itself. It does not keep the output of a call whose first argument is
    a word in `skipped`, or is not a plain word, because that output can show secrets. For each kept call, a
    `shell.output_located` fact names the call's offset, and `shell.call_progressed` facts carry its output.
    """

    program: ProgramName
    skipped: Annotated[tuple[SkippedWord, ...], Field(max_length=100)] = ()

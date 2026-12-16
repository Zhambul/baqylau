# Copyright (c) 2026 Zhambyl Yermagambet
"""Publish the own output of the captured calls of a shell (`ShellCapture`)."""

from typing import Annotated, Literal

from pydantic import Field

from baqylau_extension_api.core.base import CorePayloadModel
from baqylau_extension_api.core.content import Content
from baqylau_extension_api.core.states import OutputMode
from baqylau_extension_api.models.base import OpaqueId


class ShellCallProgressed(CorePayloadModel):
    """Record one ordered change of the own output of one captured call, before a pipe or a substitution takes it.

    `call_offset` is the index of the first character of the call's simple command in the shell's command; the
    `shell.output_located` fact of the call's copy names the same offset.
    """

    kind: Literal["shell.call_progressed"] = "shell.call_progressed"
    shell_id: OpaqueId
    call_offset: Annotated[int, Field(ge=0)]
    ordinal: int
    content: Content
    mode: OutputMode

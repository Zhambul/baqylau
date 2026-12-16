# Copyright (c) 2026 Zhambyl Yermagambet
"""Group declared contributions without callback dictionaries."""

from typing import Annotated

from pydantic import Field

from baqylau_extension_api.manifest.captures import ShellCapture
from baqylau_extension_api.manifest.data import DocumentDefinition, EntryTypeDefinition
from baqylau_extension_api.manifest.observers import DeclaredProcessingSelection
from baqylau_extension_api.manifest.operations import (
    CommandDefinition,
    PublicService,
    QueryDefinition,
    ServiceRequirement,
)
from baqylau_extension_api.manifest.processes import MODEL_CALL_SECONDS, ProcessDeclaration
from baqylau_extension_api.manifest.views import TerminalView, WebView
from baqylau_extension_api.models.base import WireModel, unused


class Contributions(WireModel):
    """Describe all feature registrations before a worker starts."""

    event_types: Annotated[tuple[DocumentDefinition, ...], Field(max_length=1000)] = ()
    entry_types: Annotated[tuple[EntryTypeDefinition, ...], Field(max_length=1000)] = ()
    source_types: Annotated[tuple[DocumentDefinition, ...], Field(max_length=1000)] = ()
    collections: Annotated[tuple[DocumentDefinition, ...], Field(max_length=1000)] = ()
    processing: Annotated[tuple[DeclaredProcessingSelection, ...], Field(max_length=5)] = ()
    queries: Annotated[tuple[QueryDefinition, ...], Field(max_length=1000)] = ()
    commands: Annotated[tuple[CommandDefinition, ...], Field(max_length=1000)] = ()
    services: Annotated[tuple[PublicService, ...], Field(max_length=100)] = ()
    consumes: Annotated[tuple[ServiceRequirement, ...], Field(max_length=100)] = ()
    web: Annotated[tuple[WebView, ...], Field(max_length=100)] = ()
    terminal: Annotated[tuple[TerminalView, ...], Field(max_length=100)] = ()
    processes: Annotated[tuple[ProcessDeclaration, ...], Field(max_length=100)] = ()
    shell_captures: Annotated[tuple[ShellCapture, ...], Field(max_length=10, exclude_if=unused)] = ()
    uses_inference: bool = False
    uses_sessions: bool = False

    @property
    def host_work_seconds(self) -> float:
        """The longest host work that one call can wait for: the slowest declared program, or a model call."""
        seconds = [process.max_seconds for process in self.processes]
        if self.uses_inference:
            seconds.append(MODEL_CALL_SECONDS)
        return max(seconds, default=0)

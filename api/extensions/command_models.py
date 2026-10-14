# Copyright (c) 2026 Zhambyl Yermagambet
"""Typed durable command submissions."""

from baqylau_extension_api.models.base import Identifier
from baqylau_extension_api.models.documents import DocumentText
from pydantic import BaseModel


class ExtensionCommandRequest(BaseModel):
    """Submit one command with its stable request key."""

    scope: str
    request_key: Identifier
    arguments: DocumentText
    expected_state_revision: Identifier | None = None

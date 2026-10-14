# Copyright (c) 2026 Zhambyl Yermagambet
"""Provide the new session draft request module."""

# One per-directory new-session draft (sequence resolves write races).
from pydantic import BaseModel

from api.common.models.fields import FiniteNumber, PathText


class NewSessionDraftRequest(BaseModel):
    """Represent new session draft request."""

    working_directory: PathText = ""
    text: str
    sequence: FiniteNumber

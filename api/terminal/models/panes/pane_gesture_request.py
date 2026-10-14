# Copyright (c) 2026 Zhambyl Yermagambet
"""Provide the pane gesture request module."""

# The base every pane gesture shares: what only the keypress process observes.
from pydantic import BaseModel

from api.common.models.fields import RequiredPathText


class PaneGestureRequest(BaseModel):
    """Represent pane gesture request."""

    working_directory: RequiredPathText
    window_id: str | None = None

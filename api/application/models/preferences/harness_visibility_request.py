# Copyright (c) 2026 Zhambyl Yermagambet
"""Set the visibility of one harness."""

from pydantic import BaseModel, Field


class HarnessVisibilityRequest(BaseModel):
    """Select the harness to show or hide."""

    harness: str = Field(pattern=r"^[a-z][a-z0-9_]*$", max_length=128)
    enabled: bool

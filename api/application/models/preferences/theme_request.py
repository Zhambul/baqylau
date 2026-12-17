# Copyright (c) 2026 Zhambyl Yermagambet
"""Define the dashboard theme change."""

from pydantic import BaseModel

from domain.preferences import Theme


class ThemeRequest(BaseModel):
    """Select the dashboard theme."""

    theme: Theme

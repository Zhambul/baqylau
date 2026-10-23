# Copyright (c) 2026 Zhambyl Yermagambet
"""Give product code a monotonic time that moves only when the code sleeps."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from types import ModuleType

    import pytest


@dataclass
class FakeTime:
    """Replace the `time` module of a product module, so that a time limit ends without a real wait.

    With a sleep that does nothing and the real clock, a wait until a time
    limit uses a full processor until the limit.
    """

    now: float = 0

    def monotonic(self) -> float:
        """Read the fake time.

        Returns:
            The seconds since the start.

        """
        return self.now

    def sleep(self, seconds: float) -> None:
        """Move the fake time."""
        self.now += seconds

    def install(self, monkeypatch: pytest.MonkeyPatch, module: ModuleType) -> None:
        """Make the module read this time through its `time` name."""
        monkeypatch.setattr(module, "time", self)

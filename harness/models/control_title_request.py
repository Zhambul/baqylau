# Copyright (c) 2026 Zhambyl Yermagambet
"""Define the result of an automatic name that the harness model makes."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from harness.models.control_outcomes import ControlResult


@dataclass(frozen=True, kw_only=True)
class TitleRequestedResult(ControlResult):
    """Represent an automatic name that the harness asked its own model for.

    The harness typed its command, and its model makes the title. That can
    take many seconds. `confirm` waits for the title and gives the final
    result. It does not use the terminal, so the control service calls it
    after it leaves the session gate: a Stop or a Send of the session does
    not wait for the model.
    """

    confirm: Callable[[], ControlResult]

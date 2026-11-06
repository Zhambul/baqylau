# Copyright (c) 2026 Zhambyl Yermagambet
"""Declare the automations and the state of their runs."""

from __future__ import annotations

import re
from typing import Annotated

from pydantic import BaseModel, BeforeValidator, ConfigDict, Field, model_validator

from domain.ids import HarnessName, WindowId

DURATION_PATTERN = re.compile(r"(?P<count>\d+)(?P<unit>[smhd])")
# The units of a duration, and the seconds of each unit in the same order.
UNITS = "smhd"
UNIT_SECONDS = (1, 60, 3600, 86400)
# A run with no end report after this time (three hours) gets one warning.
DEFAULT_TIMEOUT_SECONDS = 10800
# A model that a person writes: a wrong key is an error.
WRITTEN = ConfigDict(extra="forbid", frozen=True)
# A model that the runner changes while it works.
CHANGING = ConfigDict(extra="forbid")


def duration_seconds(duration: str | int) -> int:
    """Change a duration such as `10m` into seconds.

    Returns:
        The number of seconds. A number is already in seconds.

    Raises:
        ValueError: If the text is not a number with `s`, `m`, `h` or `d`.

    """
    if not isinstance(duration, str):
        return duration
    match = DURATION_PATTERN.fullmatch(duration.strip())
    if match is None:
        msg = f"a duration is a number with s, m, h or d, not {duration!r}"
        raise ValueError(msg)
    unit_seconds = UNIT_SECONDS[UNITS.index(match["unit"])]
    return int(match["count"]) * unit_seconds


Duration = Annotated[int, BeforeValidator(duration_seconds), Field(gt=0)]


class Automation(BaseModel):
    """One automation: a check, how often it runs, and the session that a change starts."""

    model_config = WRITTEN

    name: Annotated[str, Field(pattern=r"^[a-z0-9][a-z0-9-]*$")]
    check: str
    every: Duration
    directory: str
    prompt: str
    harness: HarnessName
    model: str | None = None
    effort: str | None = None
    timeout: Duration = DEFAULT_TIMEOUT_SECONDS


class AutomationFile(BaseModel):
    """The automations file. Each `[[automation]]` table is one automation."""

    model_config = WRITTEN

    automation: tuple[Automation, ...] = ()

    @model_validator(mode="after")
    def _names_are_unique(self) -> AutomationFile:
        names = [automation.name for automation in self.automation]
        if len(names) != len(set(names)):
            msg = "two automations have the same name"
            raise ValueError(msg)
        return self


class AutomationRun(BaseModel):
    """A session that an automation started, and that did not report its end."""

    model_config = CHANGING

    window_id: WindowId | None
    started_at: float
    warned: bool = False


class AutomationState(BaseModel):
    """What the runner knows about one automation."""

    model_config = CHANGING

    # The output of the last check that the runner accepted.
    output: str | None = None
    checked_at: float = 0
    run: AutomationRun | None = None
    # The output whose launch the dashboard refused. It stops a second message.
    refused_output: str | None = None


class AutomationStates(BaseModel):
    """The state of all automations, by name."""

    model_config = CHANGING

    automations: dict[str, AutomationState] = Field(default_factory=dict)

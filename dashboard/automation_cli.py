# Copyright (c) 2026 Zhambyl Yermagambet
"""Run the automations, or end the run of one automation.

`baqylau-automations run` does the next step of each automation in the
automations file. A launchd agent runs it each minute. A session that an
automation started runs `baqylau-automations finish <name> <result>` at its end.
"""

from __future__ import annotations

import sys
import time
import tomllib
from pathlib import Path
from typing import TYPE_CHECKING

from pydantic import ValidationError

from dashboard import automation_effects as effects, automation_launch
from dashboard.automation_files import automation_file_path, locked_states, read_automations, state_directory
from dashboard.automation_models import AutomationState
from dashboard.automation_runner import AutomationServices, advance, finish

if TYPE_CHECKING:
    from collections.abc import Sequence

SUCCESS_EXIT_CODE = 0
FAILURE_EXIT_CODE = 1
USAGE_EXIT_CODE = 2
USAGE = "usage: baqylau-automations run | finish <name> <result>\n"
COMMAND_PATH = Path(__file__).resolve().parents[1] / "bin" / "baqylau-automations"


def main(arguments: Sequence[str] | None = None) -> int:
    """Run the command in the arguments.

    Returns:
        The exit code.

    """
    words = tuple(sys.argv[1:] if arguments is None else arguments)
    match words:
        case ("run",):
            return _run()
        case ("finish", name, summary):
            with locked_states(state_directory()) as states:
                finish(name, summary, states, _services())
            return SUCCESS_EXIT_CODE
        case _:
            sys.stderr.write(USAGE)
            return USAGE_EXIT_CODE


def _run() -> int:
    path = automation_file_path()
    try:
        automation_file = read_automations(path)
    except (OSError, tomllib.TOMLDecodeError, ValidationError) as error:
        effects.report(f"the automations file {path} is not correct: {error}")
        return FAILURE_EXIT_CODE
    services = _services()
    for automation in automation_file.automation:
        with locked_states(state_directory()) as states:
            advance(automation, states.automations.setdefault(automation.name, AutomationState()), services)
    return SUCCESS_EXIT_CODE


def _services() -> AutomationServices:
    return AutomationServices(
        check=effects.check_output,
        launch=automation_launch.launch,
        notify=effects.notify,
        now=time.time,
        command=str(COMMAND_PATH),
    )

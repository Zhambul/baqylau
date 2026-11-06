# Copyright (c) 2026 Zhambyl Yermagambet
"""Start a session when the check of an automation gives a new output.

An automation is a check command, how often to run it, and a prompt. When the
output of the check changes, the runner asks the dashboard to start a session
with the prompt. The first output only sets the start point. Each automation has
at most one run at a time: a run ends when its session runs the `finish`
command, and a run that sends no end report gets one warning.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import TYPE_CHECKING

from dashboard import automation_messages as messages
from dashboard.automation_launch import LaunchAnswer
from dashboard.automation_models import Automation, AutomationRun

if TYPE_CHECKING:
    from dashboard.automation_models import AutomationState, AutomationStates


@dataclass(frozen=True)
class AutomationServices:
    """The effects of the runner outside its state, so that a test can replace them."""

    check: Callable[[Automation], str | None]
    launch: Callable[[Automation, str], LaunchAnswer]
    notify: Callable[[str], None]
    now: Callable[[], float]
    # The command that a session runs to report its end.
    command: str


def advance(
    automation: Automation, automation_state: AutomationState, automation_services: AutomationServices,
) -> None:
    """Do the next step of one automation."""
    now = automation_services.now()
    if automation_state.run is not None:
        _warn_when_late(automation, automation_state.run, automation_services, now)
        return
    if now - automation_state.checked_at < automation.every:
        return
    automation_state.checked_at = now
    current = automation_services.check(automation)
    if current is None or current == automation_state.output:
        return
    if automation_state.output is None:
        automation_state.output = current
        return
    _start(automation, automation_state, current, automation_services)


def finish(
    name: str, summary: str, automation_states: AutomationStates, automation_services: AutomationServices,
) -> None:
    """End the open run of an automation, and send its result."""
    automation_state = automation_states.automations.get(name)
    automation_run = None if automation_state is None else automation_state.run
    if automation_state is not None:
        automation_state.run = None
    duration = None if automation_run is None else automation_services.now() - automation_run.started_at
    automation_services.notify(messages.ended(name, summary, duration))


def _start(
    automation: Automation, automation_state: AutomationState, current: str, automation_services: AutomationServices,
) -> None:
    previous = automation_state.output or ""
    prompt = messages.prompt(automation, previous, current, automation_services.command)
    answer = automation_services.launch(automation, prompt)
    if answer.started:
        automation_state.output = current
        automation_state.refused_output = None
        automation_state.run = AutomationRun(window_id=answer.window_id, started_at=automation_state.checked_at)
        automation_services.notify(messages.started(automation, previous, current, answer.window_id))
    elif automation_state.refused_output != current:
        automation_state.refused_output = current
        automation_services.notify(messages.refused(automation, current, answer.reason))


def _warn_when_late(
    automation: Automation, automation_run: AutomationRun, automation_services: AutomationServices, now: float,
) -> None:
    if automation_run.warned or now - automation_run.started_at < automation.timeout:
        return
    automation_run.warned = True
    automation_services.notify(messages.late(automation, automation_run.window_id, automation_services.command))

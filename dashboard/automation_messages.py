# Copyright (c) 2026 Zhambyl Yermagambet
"""Write the prompt of an automation session and the Telegram messages of a run.

All texts that a person reads are in this module, so that they are easy to
review.
"""

from __future__ import annotations

from string import Template
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from dashboard.automation_models import Automation
    from domain.ids import WindowId

SECONDS_IN_MINUTE = 60


def prompt(automation: Automation, previous: str, current: str, command: str) -> str:
    """Return the first message of the session.

    The prompt of the automation can use `$name`, `$previous` and `$current`.
    The runner adds the instruction to report the end of the run.

    Returns:
        The first message of the session.

    """
    text = Template(automation.prompt).safe_substitute(
        name=automation.name, previous=previous, current=current,
    )
    return (
        f"{text}\n\n"
        f'This session is the automation "{automation.name}". When your work ends, also when you '
        f"stop early, run this command one time, with the result in one line:\n"
        f'{command} finish {automation.name} "<result>"'
    )


def started(automation: Automation, previous: str, current: str, window_id: WindowId | None) -> str:
    """Return the message for a launch that the dashboard accepted.

    Returns:
        The message.

    """
    return (
        f"Automation {automation.name} started: the check changed from {previous} to {current}. "
        f"Window: {window_id}. If no end report comes in {_minutes(automation.timeout)} minutes, "
        f"you get a warning."
    )


def refused(automation: Automation, current: str, reason: str | None) -> str:
    """Return the message for a launch that the dashboard refused.

    Returns:
        The message.

    """
    return (
        f"Automation {automation.name} did not start for {current}. Reason: {reason}. "
        f"The runner tries again each {_minutes(automation.every)} minutes."
    )


def late(automation: Automation, window_id: WindowId | None, command: str) -> str:
    """Return the warning for a run with no end report.

    Returns:
        The message.

    """
    return (
        f"Automation {automation.name} sent no end report in {_minutes(automation.timeout)} minutes. "
        f"Look at window {window_id}. The automation starts no new session until the run ends. "
        f'To end the run, enter: {command} finish {automation.name} "<result>"'
    )


def ended(name: str, summary: str, duration: float | None) -> str:
    """Return the message for the end of a run.

    Returns:
        The message.

    """
    if duration is None:
        return f"Automation {name} ended: {summary}"
    return f"Automation {name} ended after {_minutes(duration)} minutes: {summary}"


def _minutes(seconds: float) -> int:
    return round(seconds / SECONDS_IN_MINUTE)

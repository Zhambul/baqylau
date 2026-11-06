# Copyright (c) 2026 Zhambyl Yermagambet
"""Run the check of an automation, send messages, and write the log of the runner."""

from __future__ import annotations

import subprocess  # noqa: S404 -- The user writes each check command in the automations file.
import sys
import time
from pathlib import Path
from typing import TYPE_CHECKING

from notify.channels import telegram_api

if TYPE_CHECKING:
    from dashboard.automation_models import Automation

CHECK_TIMEOUT_SECONDS = 60
SHELL = "/bin/sh"


def check_output(automation: Automation) -> str | None:
    """Run the check command of an automation in its directory.

    Returns:
        The output without the spaces at its ends, or None when the check failed.

    """
    try:
        completed = subprocess.run(  # noqa: S603 -- The user writes the check command in the automations file.
            (SHELL, "-c", automation.check),
            cwd=Path(automation.directory).expanduser(),
            capture_output=True,
            text=True,
            timeout=CHECK_TIMEOUT_SECONDS,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as error:
        report(f"{automation.name}: the check did not run: {error}")
        return None
    if completed.returncode:
        error_text = completed.stderr.strip()
        report(f"{automation.name}: the check stopped with {completed.returncode}: {error_text}")
        return None
    return completed.stdout.strip()


def notify(text: str) -> None:
    """Send a Telegram message with the credentials of the baqylau dashboard."""
    sent = telegram_api.send_message(text)
    if not sent.ok:
        report(f"the Telegram message was not sent: {sent.error}")


def report(text: str) -> None:
    """Write a line to the log of the runner."""
    sys.stderr.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')} {text}\n")

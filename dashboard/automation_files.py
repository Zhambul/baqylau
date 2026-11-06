# Copyright (c) 2026 Zhambyl Yermagambet
"""Read the automations file, and keep the state of the runs in one locked file."""

from __future__ import annotations

import fcntl
import os
import tomllib
from contextlib import contextmanager
from pathlib import Path
from typing import TYPE_CHECKING

from core.data import data_directory
from dashboard.automation_models import AutomationFile, AutomationStates

if TYPE_CHECKING:
    from collections.abc import Iterator

FILE_VARIABLE = "BAQYLAU_AUTOMATIONS_FILE"
DEFAULT_FILE = "~/.config/baqylau/automations.toml"
STATE_NAME = "automations.json"
LOCK_NAME = "automations.lock"
TEXT_ENCODING = "utf-8"


def automation_file_path() -> Path:
    """Return the path of the automations file.

    Returns:
        The path from `BAQYLAU_AUTOMATIONS_FILE`, or the default path.

    """
    return Path(os.environ.get(FILE_VARIABLE) or DEFAULT_FILE).expanduser()


def state_directory() -> Path:
    """Return the directory of the run state.

    Returns:
        The baqylau data directory.

    """
    return Path(data_directory())


def read_automations(path: Path) -> AutomationFile:
    """Read the automations file.

    Returns:
        The automations. A missing file has none.

    """
    if not path.exists():
        return AutomationFile()
    return AutomationFile.model_validate(tomllib.loads(path.read_text(encoding=TEXT_ENCODING)))


@contextmanager
def locked_states(directory: Path) -> Iterator[AutomationStates]:
    """Give the run state to one process at a time, and save it after.

    The runner and the `finish` command of a session can run at the same
    time. The lock stops one of them from writing over the other.

    Yields:
        The run state. Changes to it are saved, also when the caller fails.

    """
    directory.mkdir(parents=True, exist_ok=True)
    state_path = directory / STATE_NAME
    with (directory / LOCK_NAME).open("a", encoding=TEXT_ENCODING) as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        states = _read_states(state_path)
        try:
            yield states
        finally:
            _write_states(state_path, states)


def _read_states(path: Path) -> AutomationStates:
    if not path.exists():
        return AutomationStates()
    return AutomationStates.model_validate_json(path.read_bytes())


def _write_states(path: Path, automation_states: AutomationStates) -> None:
    temporary_path = path.with_suffix(".tmp")
    temporary_path.write_text(automation_states.model_dump_json(indent=2), encoding=TEXT_ENCODING)
    temporary_path.replace(path)

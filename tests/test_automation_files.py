# Copyright (c) 2026 Zhambyl Yermagambet
"""Tests for the automations file and the run state file."""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest
from pydantic import ValidationError

from dashboard.automation_cli import USAGE_EXIT_CODE, main
from dashboard.automation_files import locked_states, read_automations
from dashboard.automation_models import DEFAULT_TIMEOUT_SECONDS, AutomationState

if TYPE_CHECKING:
    from pathlib import Path

TEN_MINUTES = 600
AUTOMATIONS_TEXT = """
[[automation]]
name = "claude-code-update"
check = "basename $(readlink ~/.local/bin/claude)"
every = "10m"
directory = "~/code/personal/baqylau"
prompt = "/claude-code-update $previous $current"
harness = "claude_code"
"""


def test_read_automations(tmp_path: Path) -> None:
    """Verify that the runner reads durations as seconds, and that a missing file has no automations."""
    path = tmp_path / "automations.toml"
    path.write_text(AUTOMATIONS_TEXT, encoding="utf-8")

    automation = read_automations(path).automation[0]

    assert automation.every == TEN_MINUTES and automation.timeout == DEFAULT_TIMEOUT_SECONDS
    assert automation.harness == "claude_code" and automation.model is None
    assert not read_automations(tmp_path / "missing.toml").automation


def test_bad_automations_are_refused(tmp_path: Path) -> None:
    """Verify that a wrong duration and a repeated name make the file not correct."""
    path = tmp_path / "automations.toml"
    path.write_text(AUTOMATIONS_TEXT.replace('"10m"', '"10 minutes"'), encoding="utf-8")
    with pytest.raises(ValidationError, match="a duration is a number"):
        read_automations(path)

    path.write_text(AUTOMATIONS_TEXT * 2, encoding="utf-8")
    with pytest.raises(ValidationError, match="the same name"):
        read_automations(path)


def test_the_state_survives_a_failure(tmp_path: Path) -> None:
    """Verify that the run state is saved also when the caller fails."""
    with pytest.raises(RuntimeError):
        _fail_after_change(tmp_path)

    with locked_states(tmp_path) as states:
        assert states.automations["update"].output == "2.1.319"


def test_a_wrong_command_shows_the_usage(capsys: pytest.CaptureFixture[str]) -> None:
    """Verify that an unknown command shows the usage."""
    assert main(["start"]) == USAGE_EXIT_CODE
    assert capsys.readouterr().err.startswith("usage: baqylau-automations run")


def _fail_after_change(directory: Path) -> None:
    with locked_states(directory) as states:
        states.automations["update"] = AutomationState(output="2.1.319")
        msg = "the caller failed"
        raise RuntimeError(msg)

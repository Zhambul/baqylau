# Copyright (c) 2026 Zhambyl Yermagambet
"""A private test application starts no installed harness program for the plan limits."""

from pathlib import Path

from harness.services.usage_state import USAGE_INITIAL_DELAY_VARIABLE
from tests.extension_host import process_fixture


def test_plan_limits_are_read_after_the_test(tmp_path: Path) -> None:
    """The first read of the plan limits, which starts the harness programs, comes after the test ends."""
    environment = process_fixture.application_config(tmp_path).process_environment()

    assert environment[USAGE_INITIAL_DELAY_VARIABLE] == process_fixture.USAGE_DELAY_SECONDS

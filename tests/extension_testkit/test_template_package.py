# Copyright (c) 2026 Zhambyl Yermagambet
"""A new package with both views passes its own case through the kit runner (P02-T05)."""

from __future__ import annotations

import os
import subprocess  # noqa: S404 -- Run the installed modules without a shell.
import sys
from typing import TYPE_CHECKING

import pytest

from tests import host_launcher
from tests.extension_host import shared_wheel_fixture

if TYPE_CHECKING:
    from pathlib import Path

RUN_SECONDS = 300
TEST_TIMEOUT_SECONDS = 420


def created(directory: Path) -> Path:
    """Create a new package with both views.

    Returns:
        The package directory.

    """
    package = directory / "package"
    new = ("baqylau_dev", "new", "--root", str(package), "--id", "example.fresh", "--web", "--terminal")
    subprocess.run(  # noqa: S603 -- The current Python with fixed module arguments.
        (sys.executable, "-m", *new), check=True, capture_output=True, timeout=RUN_SECONDS,
    )
    return package


def runner_environment(factory: pytest.TempPathFactory) -> dict[str, str]:
    """Give the runner the host executable and a built SDK wheel, and nothing from this checkout.

    Returns:
        The environment.

    """
    sdk_wheel = shared_wheel_fixture.shared_sdk_wheel(factory)
    return {
        "PATH": os.defpath, "HOME": os.environ["HOME"],
        "BAQYLAU_HOST_EXECUTABLE": str(host_launcher.host_executable()), "BAQYLAU_SDK_WHEEL": str(sdk_wheel),
    }


@pytest.mark.timeout(TEST_TIMEOUT_SECONDS)
def test_template_passes_its_own_case(tmp_path: Path, tmp_path_factory: pytest.TempPathFactory) -> None:
    """The runner finds complete coverage for the worker, API, web, and terminal surfaces, and the case passes."""
    package = created(tmp_path)

    finished = subprocess.run(  # noqa: S603 -- Fixed arguments, no shell.
        (sys.executable, "-I", "-m", "baqylau_extension_testkit.runner", str(package)), cwd=package,
        env=runner_environment(tmp_path_factory), capture_output=True, text=True, check=False, timeout=RUN_SECONDS,
    )

    assert finished.returncode == 0, finished.stdout + finished.stderr
    assert "repeatable passed 1, failed 0" in finished.stdout

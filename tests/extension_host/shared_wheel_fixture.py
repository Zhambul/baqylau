# Copyright (c) 2026 Zhambyl Yermagambet
"""Build the SDK test wheels one time for all test processes of one run."""

import tempfile
from pathlib import Path

import pytest
from filelock import FileLock

from tests.extension_host.wheel_fixture import build_wheels
from tests.run_directory import shared_run_directory

SHARED_NAME = "sdk-wheels"


def shared_wheels(factory: pytest.TempPathFactory) -> Path:
    """Build the SDK test wheels for the run, or use the wheels that another test process built.

    The first process builds the wheels under a file lock, and the other
    processes use them. The wheels go away with the temporary directory of the
    run, so they are never older than the run. A test must not change them.

    Returns:
        The SDK test wheelhouse of `build_wheels`.

    """
    run_directory = shared_run_directory(factory)
    built = run_directory / SHARED_NAME
    with FileLock(run_directory / f"{SHARED_NAME}.lock"):
        if not built.is_dir():
            # A build that stops part way leaves no complete directory, so the next process builds again.
            partial = Path(tempfile.mkdtemp(prefix=f"{SHARED_NAME}-", dir=run_directory))
            build_wheels(partial)
            partial.rename(built)
    return built / "wheels"


def shared_sdk_wheel(factory: pytest.TempPathFactory) -> Path:
    """Find the SDK wheel in the shared test wheels.

    Returns:
        The wheel of the SDK package only.

    """
    return next(shared_wheels(factory).glob("baqylau_extension_api-*.whl"))

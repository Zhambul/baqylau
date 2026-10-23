# Copyright (c) 2026 Zhambyl Yermagambet
"""Build dependency fixtures once per test run without a network or a cache."""

from pathlib import Path

import pytest

from tests.extension_host.shared_wheel_fixture import shared_wheels


@pytest.fixture(scope="session")
def runtime_wheels(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """Supply real test wheel bytes from installed dependencies.

    Returns:
        The complete SDK test wheelhouse, which all test processes of the run share.

    """
    return shared_wheels(tmp_path_factory)

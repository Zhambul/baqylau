# Copyright (c) 2026 Zhambyl Yermagambet
"""Let the type gate runs of the policy tests in one test process share one mypy cache."""

import pytest

from tests.dev_tools.package_fixture import TYPE_CACHE_NAME
from tests.run_directory import share_type_cache


@pytest.fixture(autouse=True)
def shared_type_cache(monkeypatch: pytest.MonkeyPatch, tmp_path_factory: pytest.TempPathFactory) -> None:
    """Give each type gate run of a test the mypy cache of its test process."""
    share_type_cache(monkeypatch, tmp_path_factory, TYPE_CACHE_NAME)

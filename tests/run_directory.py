# Copyright (c) 2026 Zhambyl Yermagambet
"""Find the temporary directory that all test processes of one run share."""

import os
from pathlib import Path

import pytest

WORKER_VARIABLE = "PYTEST_XDIST_WORKER"
TYPE_CACHE_VARIABLE = "MYPY_CACHE_DIR"


def shared_run_directory(factory: pytest.TempPathFactory) -> Path:
    """Find the directory for the files that the test processes of one run share.

    Each xdist process has its own base directory in the directory of the run.
    The files go away with the temporary directory of the run.

    Returns:
        The directory of the run.

    """
    base = factory.getbasetemp()
    return base.parent if os.environ.get(WORKER_VARIABLE) else base


def share_type_cache(monkeypatch: pytest.MonkeyPatch, factory: pytest.TempPathFactory, name: str) -> Path:
    """Make each mypy run of a test use the cache of this name in the run.

    Without a cache, each mypy run reads the standard library and the installed
    packages again. mypy checks a module again when its source changes, and its
    SQLite cache accepts runs at the same time. Runs with other mypy options use
    another name, so that they do not replace the entries of each other.

    Returns:
        The cache directory.

    """
    cache = shared_run_directory(factory) / name
    monkeypatch.setenv(TYPE_CACHE_VARIABLE, str(cache))
    return cache

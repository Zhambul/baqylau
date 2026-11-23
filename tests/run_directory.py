# Copyright (c) 2026 Zhambyl Yermagambet
"""Find the temporary directories of one test run and of one test process."""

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
    """Make each mypy run of a test process use the cache of this name.

    Without a cache, each mypy run reads the standard library and the installed
    packages again. mypy checks a module again when its source changes. But the
    cache keeps one entry for each module name, and many test packages have a
    module with the same name and other contents. When two processes write one
    cache, a run can read the entry of the other package between its own reads,
    and then it reports an attribute that its own module has as missing. So
    each xdist process has its own cache, and its tests run mypy one at a time.
    Runs with other mypy options use another name, so that they do not replace
    the entries of each other.

    Returns:
        The cache directory.

    """
    cache = factory.getbasetemp() / name
    monkeypatch.setenv(TYPE_CACHE_VARIABLE, str(cache))
    return cache

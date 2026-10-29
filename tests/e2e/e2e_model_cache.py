# Copyright (c) 2026 Zhambyl Yermagambet
"""Answer the model requests of the live scenarios with replies of the same harness version.

Each worker that runs tests starts a model cache, and Claude Code sends its
model requests there (`ANTHROPIC_BASE_URL`). So the first run after a harness
update uses the real model, and a later run of the same version uses the stored
replies. Each other part of the scenario stays real: the harness, its
terminal, its tools and the application. A Claude Code in Kitty does not get the
variables of the worker, so it uses the real model.

When a scenario fails, the cache forgets the replies that it used: one bad
reply would otherwise fail each later run of this version.
`--e2e-real-model` sends each request to the real model.
"""

from __future__ import annotations

import os
from pathlib import Path
from types import MappingProxyType
from typing import TYPE_CHECKING

from tests.e2e.testkit import model_cache, model_cache_server, model_upstream

if TYPE_CHECKING:
    import pytest

DEFAULT_DIRECTORY = "~/.cache/baqylau/e2e-model-replies"
ANTHROPIC = "anthropic"
# The usage probe of the application removes this variable, so it reads the
# real usage of the account.
ANTHROPIC_ADDRESS = "ANTHROPIC_BASE_URL"
PROVIDERS = MappingProxyType({ANTHROPIC: os.environ.get(ANTHROPIC_ADDRESS, "https://api.anthropic.com")})
# A file that gets one line for each request: the test, the answer (cache or
# model) and its time. It shows how much of a run the stored replies answered.
LOG_VARIABLE = "BAQYLAU_E2E_MODEL_CACHE_LOG"
# A fixed commit date gives the commits of the scenarios the same hash in each
# run. The model sees the hash, for example in the Git state of the workspace.
COMMIT_DATE_VARIABLES = ("GIT_AUTHOR_DATE", "GIT_COMMITTER_DATE")
COMMIT_DATE = "2026-01-01T00:00:00Z"


class ModelCachePlugin:
    """Start each test in the model cache, and forget the replies of a failed test."""

    def __init__(self, running: model_cache_server.RunningCache) -> None:
        """Use the model cache of this worker."""
        self.running = running

    def pytest_runtest_logstart(self, nodeid: str) -> None:
        """Start a test in the model cache before its fixtures."""
        self.running.cache.begin(nodeid)

    def pytest_runtest_logreport(self, report: pytest.TestReport) -> None:
        """Forget the replies of a failed test."""
        if report.failed:
            self.running.cache.fail()

    def pytest_unconfigure(self) -> None:
        """Stop the model cache."""
        self.running.stop()


def pytest_addoption(parser: pytest.Parser) -> None:
    """Add the options of the model cache."""
    group = parser.getgroup("baqylau live harness tests")
    group.addoption(
        "--e2e-model-cache",
        default=DEFAULT_DIRECTORY,
        help="directory of the model replies of each harness version",
    )
    group.addoption(
        "--e2e-real-model",
        action="store_true",
        help="send each model request to the real model, and store no reply",
    )


def pytest_configure(config: pytest.Config) -> None:
    """Start the model cache in a process that runs tests."""
    # The controller of the xdist workers runs no test.
    controller = not hasattr(config, "workerinput") and config.getoption("numprocesses", default=None)
    if controller or config.getoption("--e2e-real-model"):
        return
    log = os.environ.get(LOG_VARIABLE)
    cache = model_cache.ModelCache(
        Path(config.getoption("--e2e-model-cache")).expanduser(),
        model_upstream.Upstream(PROVIDERS),
        log=None if log is None else Path(log),
    )
    running = model_cache_server.RunningCache(cache)
    config.pluginmanager.register(ModelCachePlugin(running))
    os.environ[ANTHROPIC_ADDRESS] = running.url(ANTHROPIC)
    for name in COMMIT_DATE_VARIABLES:
        os.environ.setdefault(name, COMMIT_DATE)

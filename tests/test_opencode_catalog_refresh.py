# Copyright (c) 2026 Zhambyl Yermagambet
"""An OpenCode catalog read waits for the native models only once.

The native model read starts an OpenCode server: about 1.4 s of CPU, and 2 to
8 s, or more than 15 s on a busy computer. Each catalog read after 60 s waited
for it, and a failed read failed the request (e2e: HTTP 500, and a client time
limit of 10 s in the new-session form).
"""

import threading
from pathlib import Path

import pytest

from harness.impl.opencode2 import catalog, model_catalog
from harness.models.catalog import ModelOption, QueryContext
from harness.runtime import HarnessRuntimeConfig

OLD = (ModelOption("old", "Old", default=True),)
NEW = (ModelOption("new", "New", default=True),)
QUERY = QueryContext(None, None)
WAIT_SECONDS = 5


class NativeModels:
    """Give the models of each native read in order, and fail when they end."""

    def __init__(self, *reads: tuple[ModelOption, ...]) -> None:
        """Keep the reads."""
        self.reads = list(reads)

    def read(self, _runtime: HarnessRuntimeConfig) -> tuple[ModelOption, ...]:
        """Return the next models.

        Returns:
            The models of this read.

        Raises:
            OSError: When no read is left, like a native process that failed.

        """
        if not self.reads:
            message = "the native read failed"
            raise OSError(message)
        return self.reads.pop(0)


def _catalog(monkeypatch: pytest.MonkeyPatch, native: NativeModels) -> catalog.OpenCodeCatalog:
    monkeypatch.setattr(model_catalog, "read", native.read)
    monkeypatch.setattr(catalog, "REFRESH_SECONDS", 0)
    return catalog.OpenCodeCatalog(HarnessRuntimeConfig("opencode2", Path("opencode2")))


def _read_during_refresh(opencode_catalog: catalog.OpenCodeCatalog) -> tuple[ModelOption, ...] | None:
    models = opencode_catalog.read(QUERY).models
    for thread in threading.enumerate():
        if thread.name == catalog.REFRESH_THREAD:
            thread.join(WAIT_SECONDS)
    return models


def test_old_models_refresh_in_the_background(monkeypatch: pytest.MonkeyPatch) -> None:
    """The read after the refresh time gives the old models at once, and a later read the new ones."""
    opencode_catalog = _catalog(monkeypatch, NativeModels(OLD, NEW))

    first = opencode_catalog.read(QUERY).models
    during = _read_during_refresh(opencode_catalog)

    assert (first, during) == (OLD, OLD)
    assert opencode_catalog.snapshot is not None
    assert opencode_catalog.snapshot.models == NEW


def test_a_failed_refresh_keeps_the_last_models(monkeypatch: pytest.MonkeyPatch) -> None:
    """A native read that fails in the background does not fail a catalog request."""
    opencode_catalog = _catalog(monkeypatch, NativeModels(OLD))
    opencode_catalog.read(QUERY)

    _read_during_refresh(opencode_catalog)

    assert opencode_catalog.read(QUERY).models == OLD

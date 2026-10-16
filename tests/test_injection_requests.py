# Copyright (c) 2026 Zhambyl Yermagambet
"""A request gets the singletons of its application with no worker thread for each node of the graph."""

from __future__ import annotations

import threading
from typing import TYPE_CHECKING, Annotated
from unittest.mock import AsyncMock

from fastapi import Depends, FastAPI
from fastapi.dependencies import utils as dependency_utils
from fastapi.testclient import TestClient
from starlette.concurrency import run_in_threadpool

from app import injection

if TYPE_CHECKING:
    import pytest

READER_PATH = "/reader"
WEB = FastAPI()


class Store:
    """Stand for a store that the graph opens once."""

    def __init__(self) -> None:
        """Keep the name of the thread that built the store."""
        self.built_on = threading.current_thread().name


class Reader:
    """Stand for a service that the graph builds from the store."""

    def __init__(self, store: Store) -> None:
        """Keep the store and the name of the thread that built the reader."""
        self.store = store
        self.built_on = threading.current_thread().name


@injection.singleton
def store() -> Store:
    """Open the store.

    Returns:
        The store.

    """
    return Store()


@injection.singleton
def reader(opened: Annotated[Store, Depends(store)]) -> Reader:
    """Build the reader from the store.

    Returns:
        The reader.

    """
    return Reader(opened)


@WEB.get(READER_PATH)
async def read_reader(found: Annotated[Reader, Depends(reader)]) -> tuple[int, str]:
    """Name the reader, and the thread of the event loop.

    Returns:
        The identity of the reader and the name of the thread.

    """
    return id(found), threading.current_thread().name


def test_a_request_builds_each_node_once() -> None:
    """The first request builds each node of the graph on a worker thread, and the next requests reuse it."""
    instances = injection.registry()
    WEB.state.instances = instances
    with TestClient(WEB) as client:
        first = client.get(READER_PATH).json()
        second = client.get(READER_PATH).json()

    built = injection.resolve(instances, reader)
    assert first[0] == second[0] == id(built)
    assert built.store is injection.resolve(instances, store)
    assert first[1] not in {built.built_on, built.store.built_on}


def test_a_built_graph_needs_no_worker_thread(monkeypatch: pytest.MonkeyPatch) -> None:
    """FastAPI runs each synchronous dependency on a worker thread; a built singleton needs none.

    A route used to make one thread hop for each node of its graph: about ten
    for the terminal section read that each pane makes every few seconds.
    """
    instances = injection.registry()
    injection.resolve(instances, reader)
    WEB.state.instances = instances
    hop = AsyncMock(side_effect=run_in_threadpool)
    monkeypatch.setattr(dependency_utils, "run_in_threadpool", hop)
    with TestClient(WEB) as client:
        found = client.get(READER_PATH).json()

    assert found[0] == id(injection.resolve(instances, reader))
    assert not hop.await_args_list

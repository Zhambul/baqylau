# Copyright (c) 2026 Zhambyl Yermagambet
"""Reference fixtures for real-terminal E2E cases."""

from __future__ import annotations

import fcntl
import os
import tempfile
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

from terminal.impl.kitty import plugin as kitty_plugin_module
from tests.e2e.testkit import (
    orphan_watch,
    policy,
    references as refs,
    status_colors,
    terminal_models,
    terminals as terminal_testkit,
)
from tests.parallel_order import FOCUS_MARKER

if TYPE_CHECKING:
    from collections.abc import Iterator

    from sdk.client import BaqylauClient

FOCUS_LOCK = Path(tempfile.gettempdir()) / f"baqylau-e2e-kitty-focus-{os.getuid()}.lock"
FOCUS_GATE = FOCUS_LOCK.with_suffix(".gate")


@pytest.fixture(scope="session")
def kitty_data_directory(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """Create the data directory of the Kitty test application.

    Returns:
        The data directory that also holds the isolated harness state.

    """
    return Path(tmp_path_factory.mktemp("baqylau-kitty-data"))


@pytest.fixture(scope="session")
def stayed_process_sweep(workspace: str) -> Iterator[None]:
    """Kill the processes that still work in the session workspace when the worker ends.

    A CLI stays after its Kitty tab closed when it ignores the hangup, as the
    OpenCode2 beta can (see `orphan_watch`).

    Yields:
        Nothing, while the worker runs.

    """
    yield
    orphan_watch.kill_processes_in(Path(workspace))


@pytest.fixture
def terminal_focus_lock(request: pytest.FixtureRequest) -> Iterator[None]:
    """Run a scenario that reads the Kitty focus alone.

    The workers share one Kitty. A launch, a pane or a closed tab on one
    worker can move the focus, so a focus scenario takes the lock alone, and
    each other scenario shares it.

    Yields:
        Nothing, while the scenario holds the lock.

    """
    exclusive = request.node.get_closest_marker(FOCUS_MARKER) is not None
    with FOCUS_GATE.open("a") as gate, FOCUS_LOCK.open("a") as lock:
        # A waiting focus scenario holds the gate, so that no new scenario
        # starts before it.
        fcntl.flock(gate, fcntl.LOCK_EX)
        fcntl.flock(lock, fcntl.LOCK_EX if exclusive else fcntl.LOCK_SH)
        if not exclusive:
            fcntl.flock(gate, fcntl.LOCK_UN)
        yield


@pytest.fixture
def terminal_color_reader() -> status_colors.KittyTabColorReader:
    """Return the real Kitty tab color reader.

    Returns:
        The real Kitty tab color reader.

    """
    return status_colors.KittyTabColorReader()


@pytest.fixture
def terminal_pane_geometries() -> refs.References[terminal_models.PaneGeometry]:
    """Return pane geometry references.

    Returns:
        Pane geometry references.

    """
    return refs.References("terminal pane geometry")


@pytest.fixture
def terminal_focuses() -> refs.References[terminal_models.TerminalFocus]:
    """Return terminal focus references.

    Returns:
        Terminal focus references.

    """
    return refs.References("terminal focus")


@pytest.fixture
def real_terminal_driver(
    client: BaqylauClient,
    wait_policy: policy.WaitPolicy,
) -> terminal_testkit.RealTerminalDriver:
    """Build the real-terminal test driver.

    Returns:
        The driver with the supplied client, Kitty plugin, and wait policy.

    """
    return terminal_testkit.RealTerminalDriver(client, kitty_plugin_module.kitty_plugin(), wait_policy)

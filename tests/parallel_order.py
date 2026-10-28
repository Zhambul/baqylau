# Copyright (c) 2026 Zhambyl Yermagambet
"""Give the xdist workers the tests with a longer declared time limit first.

xdist sends a worker one test at a time (`--maxschedchunk=1` in pytest.ini), in
the collection order. A long test that starts near the end of a parallel run
makes the run wait for it alone, and a long time limit is the sign of a long
test. So the tests with a longer limit come first. The sort is stable, so the
other tests keep their order. The live tests in `tests/e2e` keep their own
order, and a run in one process keeps the collection order.

Before all of them come the focus scenarios. A focus scenario uses Kitty
alone, so each other terminal scenario waits for it. The terminal scenarios
come one after the other in the collection, so in the middle of a run each
worker ran one of them, and all workers waited 8 to 27 s. At the start of a
run, the other workers run scenarios with no terminal.
"""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    import pytest

E2E_ROOT = Path(__file__).resolve().parent / "e2e"
FOCUS_MARKER = "terminal_focus"


def pytest_collection_modifyitems(session: pytest.Session) -> None:
    """Put the focus scenarios, then the tests with a longer declared time limit, first in an xdist worker."""
    if hasattr(session.config, "workerinput"):
        session.items.sort(key=run_order)


def run_order(node: pytest.Item) -> tuple[bool, float]:
    """Give the sort key of one test.

    Returns:
        False for a focus scenario, and the negative declared time limit.

    """
    return node.get_closest_marker(FOCUS_MARKER) is None, -declared_time_limit(node)


def declared_time_limit(node: pytest.Item) -> float:
    """Read the time limit that a test declares with the timeout marker.

    Returns:
        The limit in seconds, or 0 for a test with no marker and for a live test.

    """
    marker = node.get_closest_marker("timeout")
    if marker is None or node.path.is_relative_to(E2E_ROOT):
        return 0
    declared = (*marker.args, marker.kwargs.get("timeout", 0))
    return float(declared[0])

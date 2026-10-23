# Copyright (c) 2026 Zhambyl Yermagambet
"""Give the xdist workers the tests with a longer declared time limit first.

xdist sends a worker one test at a time (`--maxschedchunk=1` in pytest.ini), in
the collection order. A long test that starts near the end of a parallel run
makes the run wait for it alone, and a long time limit is the sign of a long
test. So the tests with a longer limit come first. The sort is stable, so the
other tests keep their order. The live tests in `tests/e2e` keep their own
order, and a run in one process keeps the collection order.
"""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    import pytest

E2E_ROOT = Path(__file__).resolve().parent / "e2e"


def pytest_collection_modifyitems(session: pytest.Session) -> None:
    """Put the tests with a longer declared time limit first in an xdist worker."""
    if hasattr(session.config, "workerinput"):
        session.items.sort(key=declared_time_limit, reverse=True)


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

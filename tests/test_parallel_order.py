# Copyright (c) 2026 Zhambyl Yermagambet
"""An xdist worker runs the tests with a longer declared time limit first."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from types import SimpleNamespace
from typing import cast

import pytest

from tests import parallel_order

LONG_SECONDS = 180
SHORT_SECONDS = 60
FIRST = "first"
LONG = "long"
UNIT_PATH = Path(__file__)
LIVE_PATH = parallel_order.E2E_ROOT / "test_scenarios.py"


@dataclass(frozen=True)
class StandInTest:
    """Give the name, the path, and the timeout marker of one collected test."""

    name: str
    marker: pytest.Mark | None = None
    path: Path = UNIT_PATH

    def get_closest_marker(self, name: str) -> pytest.Mark | None:
        """Find the marker of the given name.

        Returns:
            The timeout marker, if the test has one.

        """
        if self.marker is None or self.marker.name != name:
            return None
        return self.marker


def limited(name: str, seconds: int, path: Path = UNIT_PATH) -> StandInTest:
    """Make a test with a positional time limit.

    Returns:
        The test.

    """
    return StandInTest(name, pytest.mark.timeout(seconds).mark, path)


def ordered(tests: list[StandInTest], *, worker: bool) -> list[str]:
    """Sort the tests as a worker or as a run in one process.

    Returns:
        The names of the tests in the new order.

    """
    config = SimpleNamespace(workerinput={}) if worker else SimpleNamespace()
    session = SimpleNamespace(config=config, items=tests)
    parallel_order.pytest_collection_modifyitems(cast("pytest.Session", session))
    return [test.name for test in tests]


def test_limit_comes_from_the_timeout_marker() -> None:
    """A positional or a keyword limit counts; a test with no marker and a live test count as 0."""
    keyword = StandInTest("keyword", pytest.mark.timeout(timeout=SHORT_SECONDS).mark)

    limits = [
        parallel_order.declared_time_limit(cast("pytest.Item", test))
        for test in (limited("positional", LONG_SECONDS), keyword, StandInTest("none"),
                     limited("live", LONG_SECONDS, LIVE_PATH))
    ]

    assert limits == [LONG_SECONDS, SHORT_SECONDS, 0, 0]


def test_worker_puts_long_limits_first() -> None:
    """The longest limit is first, and tests with the same limit keep the collection order."""
    tests = [StandInTest(FIRST), limited("short", SHORT_SECONDS), StandInTest("second"),
             limited(LONG, LONG_SECONDS), limited("live", LONG_SECONDS, LIVE_PATH)]

    assert ordered(tests, worker=True) == [LONG, "short", FIRST, "second", "live"]


def test_worker_puts_focus_scenarios_first() -> None:
    """A focus scenario uses Kitty alone, so it runs before the other workers start terminal scenarios."""
    tests = [limited(LONG, LONG_SECONDS), StandInTest(FIRST, path=LIVE_PATH),
             StandInTest("focus", pytest.mark.terminal_focus.mark, LIVE_PATH)]

    assert ordered(tests, worker=True) == ["focus", LONG, FIRST]


def test_one_process_keeps_the_order() -> None:
    """Without xdist the collection order does not change."""
    tests = [StandInTest(FIRST), limited(LONG, LONG_SECONDS)]

    assert ordered(tests, worker=False) == [FIRST, LONG]

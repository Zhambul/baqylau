# Copyright (c) 2026 Zhambyl Yermagambet
"""The test processes of one run build the SDK test wheels one time and share them."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import cast

import pytest

from tests.extension_host import shared_wheel_fixture
from tests.run_directory import WORKER_VARIABLE

WHEELS = "wheels"
SHARED = Path(shared_wheel_fixture.SHARED_NAME, WHEELS)


@dataclass(frozen=True)
class StandInFactory:
    """Give the base temporary directory of one test process."""

    base: Path

    def getbasetemp(self) -> Path:
        """Make and give the base directory.

        Returns:
            The directory.

        """
        self.base.mkdir(parents=True, exist_ok=True)
        return self.base


@dataclass
class CountedBuild:
    """Write an empty wheelhouse, or fail the first build, and count the builds."""

    fail_first: bool = False
    builds: list[Path] = field(default_factory=list)

    def __call__(self, directory: Path) -> Path:
        """Build the wheelhouse in the directory.

        Returns:
            The wheelhouse.

        Raises:
            RuntimeError: For the first build when it must fail.

        """
        self.builds.append(directory)
        wheelhouse = directory / WHEELS
        wheelhouse.mkdir()
        if self.fail_first and len(self.builds) == 1:
            message = "the build stopped"
            raise RuntimeError(message)
        return wheelhouse


def shared(base: Path) -> Path:
    """Get the shared wheels for a test process with this base directory.

    Returns:
        The wheelhouse.

    """
    return shared_wheel_fixture.shared_wheels(cast("pytest.TempPathFactory", StandInFactory(base)))


def test_workers_of_a_run_share_one_build(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Two xdist processes get the same wheelhouse, under the run directory, from one build."""
    build = CountedBuild()
    monkeypatch.setattr(shared_wheel_fixture, "build_wheels", build)
    monkeypatch.setenv(WORKER_VARIABLE, "gw0")

    wheelhouses = (shared(tmp_path / "popen-gw0"), shared(tmp_path / "popen-gw1"))

    assert wheelhouses == (tmp_path / SHARED, tmp_path / SHARED)
    assert len(build.builds) == 1


def test_one_process_builds_in_its_own_directory(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Without xdist, the wheels are under the base directory of the process."""
    monkeypatch.setattr(shared_wheel_fixture, "build_wheels", CountedBuild())
    monkeypatch.delenv(WORKER_VARIABLE, raising=False)

    base = tmp_path / "base"

    assert shared(base) == base / SHARED


def test_stopped_build_is_built_again(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """A build that stops part way gives no shared wheels, and the next process builds again."""
    build = CountedBuild(fail_first=True)
    monkeypatch.setattr(shared_wheel_fixture, "build_wheels", build)
    monkeypatch.delenv(WORKER_VARIABLE, raising=False)

    with pytest.raises(RuntimeError):
        shared(tmp_path)
    assert not (tmp_path / shared_wheel_fixture.SHARED_NAME).exists()

    assert shared(tmp_path) == tmp_path / SHARED
    assert len(build.builds) == len(("stopped", "built again"))

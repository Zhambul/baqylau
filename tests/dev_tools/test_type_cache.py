# Copyright (c) 2026 Zhambyl Yermagambet
"""The type gate runs of one test process share one mypy cache, and a cached error still fails the gate."""

import os
from pathlib import Path

from tests.dev_tools import package_fixture as fixtures
from tests.run_directory import TYPE_CACHE_VARIABLE

ENCODING = "utf-8"
VIOLATION = "def broken() -> int:\n    return 'wrong'\n"


def test_type_gate_writes_the_run_cache(tmp_path: Path) -> None:
    """The mypy cache is in the temporary directory of the test process, not in the package."""
    fixtures.create_package(tmp_path)

    completed = fixtures.invoke(tmp_path, "types")

    cache = Path(os.environ[TYPE_CACHE_VARIABLE])
    assert completed.returncode == 0, completed.stdout
    assert cache.name == fixtures.TYPE_CACHE_NAME
    assert any(cache.iterdir())
    assert not (tmp_path / ".mypy_cache").exists()


def test_same_error_fails_two_packages(tmp_path: Path) -> None:
    """A second package with the same violation gets the error from the cache, and its gate fails too."""
    outputs = []
    for name in ("first", "second"):
        root = tmp_path / name
        root.mkdir()
        feature = fixtures.create_package(root)
        feature.write_text(f"{feature.read_text(encoding=ENCODING)}\n{VIOLATION}", encoding=ENCODING)
        completed = fixtures.invoke(root, "types")
        outputs.append((completed.returncode, "return-value" in completed.stdout))

    assert outputs == [(1, True), (1, True)]

# Copyright (c) 2026 Zhambyl Yermagambet
"""Resolve a selected input path once while it stays selected."""

from __future__ import annotations

from typing import TYPE_CHECKING

from core.input_paths import ResolvedPaths

if TYPE_CHECKING:
    from pathlib import Path


def test_selected_path_keeps_its_first_resolve(tmp_path: Path) -> None:
    """A path keeps its target while selected, and a path selected again is resolved again."""
    first = tmp_path / "first"
    second = tmp_path / "second"
    first.mkdir()
    second.mkdir()
    link = tmp_path / "link"
    link.symlink_to(first)
    paths = ResolvedPaths()
    assert paths.resolve((str(link),)) == {first.resolve()}
    link.unlink()
    link.symlink_to(second)
    assert paths.resolve((str(link),)) == {first.resolve()}
    assert paths.resolve(()) == set()
    assert paths.resolve((str(link),)) == {second.resolve()}

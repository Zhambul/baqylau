# Copyright (c) 2026 Zhambyl Yermagambet
"""Keep the watch root of a requested folder while it is the same folder, and find it again when it changes."""

from pathlib import Path
from unittest.mock import patch

from core import input_paths


def test_same_folder_keeps_its_first_resolve(tmp_path: Path) -> None:
    """A second pass over the same folders resolves no path again."""
    folder = tmp_path / "folder"
    folder.mkdir()
    roots = input_paths.WatchRoots()
    resolved = folder.resolve()
    assert roots.find((folder,)) == {resolved}

    with patch.object(Path, "resolve", side_effect=AssertionError("resolved again")):
        assert roots.find((folder,)) == {resolved}


def test_missing_folder_root_moves_down_later(tmp_path: Path) -> None:
    """A missing input is watched through its parent until its folder exists."""
    folder = tmp_path / "later"
    roots = input_paths.WatchRoots()
    assert roots.find((folder,)) == {tmp_path.resolve()}

    folder.mkdir()
    assert roots.find((folder,)) == {folder.resolve()}

    folder.rmdir()
    assert roots.find((folder,)) == {tmp_path.resolve()}


def test_link_to_another_folder_is_resolved_again(tmp_path: Path) -> None:
    """A link that names another folder now gets the root of that folder."""
    first = tmp_path / "first"
    second = tmp_path / "second"
    first.mkdir()
    second.mkdir()
    link = tmp_path / "link"
    link.symlink_to(first, target_is_directory=True)
    roots = input_paths.WatchRoots()
    assert roots.find((link,)) == {first.resolve()}

    link.unlink()
    link.symlink_to(second, target_is_directory=True)
    assert roots.find((link,)) == {second.resolve()}

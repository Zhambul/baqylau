# Copyright (c) 2026 Zhambyl Yermagambet
"""Check that the FSEvents observer reads native changes as watchdog does and keeps no memory for each change."""

from __future__ import annotations

import gc
import sys
import time
from contextlib import closing
from threading import Event
from typing import TYPE_CHECKING

import pytest

from core.input_events import InputEvents

if TYPE_CHECKING:
    from pathlib import Path

pytestmark = pytest.mark.skipif(sys.platform != "darwin", reason="FSEvents exists only on macOS")
WRITES = 600
WRITE_GAP_SECONDS = 0.003
SETTLE_SECONDS = 2.0
# Before the leak-free observer, each write kept about 8 Python memory blocks.
KEPT_BLOCKS_PER_WRITE = 1


FLAG_NAMES = (
    "is_root_changed", "is_created", "is_removed", "is_inode_meta_mod", "is_renamed",
    "is_modified", "is_owner_change", "is_xattr_mod", "is_directory",
)
TEST_PATH = "/a/b"
TEST_INODE = 7
# A created, renamed and modified directory.
COMBINED_FLAGS = 0x21B00


def test_native_change_flags_match_watchdog() -> None:
    """Each flag that the watchdog emitter reads has the value of the watchdog native event."""
    fsevents_observer = pytest.importorskip("core.fsevents_observer")
    native = pytest.importorskip("_watchdog_fsevents")
    for flags in (*(1 << bit for bit in range(24)), COMBINED_FLAGS):
        change = fsevents_observer.NativeChange(TEST_PATH, TEST_INODE, flags)
        expected = native.NativeEvent(TEST_PATH, TEST_INODE, flags, 1)
        assert _flag_values(change) == _flag_values(expected)


def test_watched_changes_wake_and_keep_no_memory(tmp_path: Path) -> None:
    """A file change under a watched root wakes the reader, and many changes keep no memory."""
    changed = Event()
    watcher = InputEvents(changed.set, (tmp_path,))
    watcher.start()
    with closing(watcher):
        watcher.update(set(), set())
        _append(tmp_path, 0)
        assert changed.wait(5)
        time.sleep(SETTLE_SECONDS)
        gc.collect()
        blocks_before = sys.getallocatedblocks()
        for index in range(WRITES):
            _append(tmp_path, index)
        time.sleep(SETTLE_SECONDS)
        gc.collect()
        kept = sys.getallocatedblocks() - blocks_before
    assert kept < WRITES * KEPT_BLOCKS_PER_WRITE


def _append(directory: Path, index: int) -> None:
    """Write one line to one of ten transcripts, then wait a short time so that FSEvents sends a separate change."""
    number = index % 10
    transcript = directory / f"session-{number}.jsonl"
    with transcript.open("a", encoding="utf-8") as stream:
        stream.write("line\n")
    time.sleep(WRITE_GAP_SECONDS)


def _flag_values(change: object) -> list[bool]:
    return [getattr(change, name) for name in FLAG_NAMES]

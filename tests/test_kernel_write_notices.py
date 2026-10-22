# Copyright (c) 2026 Zhambyl Yermagambet
"""Send one notice for a write to a file that the kernel queue watches.

The kernel queue sends its notice before the directory observer. Before, a
write to such a file sent two notices, and the second one started one more
source pass that found nothing new.
"""

from __future__ import annotations

import sys
from contextlib import closing
from threading import Event
from typing import TYPE_CHECKING

import pytest
from watchdog.events import FileCreatedEvent, FileModifiedEvent

from core.input_events import InputEvents
from tests import native_event_support

if TYPE_CHECKING:
    from pathlib import Path

TEXT_ENCODING = "utf-8"
TRANSCRIPT_NAME = "session.jsonl"


@pytest.mark.skipif(sys.platform != "darwin", reason="Only macOS watches open files with the kernel queue.")
def test_watched_write_has_no_observer_notice(tmp_path: Path) -> None:
    """A write to a file that the kernel queue watches does not send a second notice from the observer."""
    noticed = Event()
    transcript = (tmp_path / TRANSCRIPT_NAME).resolve()
    transcript.write_text("", encoding=TEXT_ENCODING)
    watcher = InputEvents(noticed.set, ())
    watcher.start()
    with closing(watcher):
        watcher.watch_files({transcript})
        noticed.clear()
        watcher.on_any_event(FileModifiedEvent(str(transcript)))
        assert not noticed.is_set()
        watcher.on_any_event(FileCreatedEvent(str(transcript)))
        assert noticed.is_set()


def test_replaced_file_keeps_observer_notice(tmp_path: Path) -> None:
    """A write to a new file at a watched path sends the observer notice before the next pass watches it."""
    noticed = Event()
    transcript = (tmp_path / TRANSCRIPT_NAME).resolve()
    transcript.write_text("", encoding=TEXT_ENCODING)
    watcher = InputEvents(noticed.set, ())
    watcher.start()
    with closing(watcher):
        watcher.watch_files({transcript})
        replacement = tmp_path / "replacement"
        replacement.write_text("new\n", encoding=TEXT_ENCODING)
        replacement.replace(transcript)
        # The kernel queue sends the notice of the replacement. The directory
        # observer watches nothing here, so the next notice is the test's.
        assert noticed.wait(5) or sys.platform != "darwin"
        noticed.clear()
        watcher.on_any_event(FileModifiedEvent(str(transcript)))
        assert noticed.is_set()


def test_truncate_sends_kernel_notice(tmp_path: Path) -> None:
    """A truncate of a watched file wakes the engine, also when only the kernel queue sends its write notices."""
    changed = Event()
    transcript = tmp_path / TRANSCRIPT_NAME
    watcher = InputEvents(changed.set, ())
    watcher.start()
    with closing(watcher):
        native_event_support.watch_empty_transcript(watcher, transcript)
        transcript.write_text("first\nsecond\n", encoding=TEXT_ENCODING)
        assert changed.wait(5)
        changed.clear()
        with transcript.open("r+b") as stream:
            stream.truncate(0)
        assert changed.wait(5)

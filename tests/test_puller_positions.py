# Copyright (c) 2026 Zhambyl Yermagambet
"""Read the resume position of a pulled source from the store only once.

Each file notice pulls about 100 sources. Before, each pull asked the store
for the last position of each source, and each answer read one row of the
large raw event table: about one quarter of the engine time, and 3 s for
each pass when the disk was slow.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, replace
from pathlib import Path
from types import SimpleNamespace
from typing import TYPE_CHECKING, cast
from unittest import mock

from engine.interpret.puller import RawEventPuller
from harness.models.interrupts import InterruptRegistry
from tests import liveness_handoff_support as handoff, source_position_support as support

if TYPE_CHECKING:
    from engine.interpret.dependencies import InterpreterDependencies
    from harness.contract import HarnessPlugin

PULLS = 3
LATER_LINES = 3
# The first pull and the pull after the failed read.
READS_AROUND_FAILURE = 2


@dataclass(frozen=True)
class PullerCase:
    """Pull one session whose only plugin source is a test transcript."""

    transcript: support.Transcript
    store: support.CountingStore
    puller: RawEventPuller

    def pull(self) -> None:
        """Pull all sources once, with no terminal windows."""
        self.puller.pull(())


def test_store_positions_are_read_once() -> None:
    """Later pulls use the position that the puller recorded, and new lines still come."""
    case = _case()
    for _ in range(PULLS):
        case.pull()
    case.transcript.lines = LATER_LINES
    case.pull()

    assert case.store.source_positions() == ["1", "2", "3"]
    assert case.store.source_reads == 1


def test_failed_read_reads_the_store_again() -> None:
    """A read that failed can have recorded a part, so the store gives the position again."""
    case = _case()
    case.pull()
    case.transcript.failing = True
    case.pull()
    case.transcript.failing = False
    case.transcript.lines = 2
    case.pull()

    assert case.store.source_positions() == ["1", "2"]
    assert case.store.source_reads == READS_AROUND_FAILURE


def _case(transcript: support.Transcript | None = None) -> PullerCase:
    transcript = support.Transcript() if transcript is None else transcript
    store = support.CountingStore()
    session = handoff.cli_session(support.SESSION_ID, os.getpid())
    plugin = SimpleNamespace(
        harness_info=getattr(session.plugin, "harness_info", None),
        sources=SimpleNamespace(for_session=lambda _session: (transcript,)),
    )
    dependencies = SimpleNamespace(
        repositories=SimpleNamespace(
            sessions=SimpleNamespace(watchable=lambda: (replace(session, plugin=cast("HarnessPlugin", plugin)),)),
            raw_events=store,
            shell_output=SimpleNamespace(find_for_session=lambda _session_id: ()),
        ),
        services=SimpleNamespace(interrupts=InterruptRegistry()),
        runtime=SimpleNamespace(terminal=None),
    )
    return PullerCase(
        transcript, store, RawEventPuller(cast("InterpreterDependencies", dependencies), lambda _where, _context: None),
    )


class _WatchedTranscript(support.Transcript):
    """A test transcript that watches one file."""

    def __init__(self, path: str) -> None:
        """Watch one file path."""
        super().__init__()
        self.path = path

    def watch_paths(self) -> tuple[str, ...]:
        """Watch the transcript file.

        Returns:
            The transcript path.

        """
        return (self.path,)


def test_watch_paths_are_resolved_once(tmp_path: Path) -> None:
    """Each file notice pulls all sources, and a resolve reads each folder of the path."""
    transcript_path = tmp_path / "session.jsonl"
    watched: list[set[Path]] = []
    case = _case(_WatchedTranscript(str(transcript_path)))
    case.puller.watch_files = watched.append
    with mock.patch.object(Path, "resolve", autospec=True, side_effect=Path.resolve) as resolve:
        for _ in range(PULLS):
            case.pull()
        transcript_resolves = [call for call in resolve.call_args_list if call.args[0] == transcript_path]

    assert transcript_resolves == [mock.call(transcript_path)]
    assert watched == [{transcript_path.resolve()} for _ in range(PULLS)]

# Copyright (c) 2026 Zhambyl Yermagambet
"""Replay Claude Code records and hooks in one order, with real transcript positions."""

from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path
from typing import TYPE_CHECKING

from engine.interpret.loop import Interpreter
from tests import storage_reads
from tests.harness_names import CLAUDE_CODE_HARNESS
from tests.plugin_tests.support_events import raw_event

if TYPE_CHECKING:
    from harness.models.raw_events import RawEvent
    from tests.plugin_tests.support_values import JsonValue
    from tests.provider_graph import ProviderGraph

FIXTURES = Path(__file__).parents[1] / "e2e" / "fixtures"
SESSION_ID = "session-one"
PROMPT_ONE = "prompt-one"
HOOK_SOURCE = "hook"


def events(application: ProviderGraph) -> storage_reads.CoreEvents:
    """Read the canonical facts of the application.

    Returns:
        The facts in cursor order.

    """
    return storage_reads.page_from(application.canonical_events, 0, storage_reads.MAX_PAGE)


def process(application: ProviderGraph, *raw_events: RawEvent) -> None:
    """Interpret the raw events in their order, then fold them into the read model."""
    for recorded in raw_events:
        application.raw_events.record((recorded,))
        application.provider("interpreter", Interpreter).translation.translate()
    application.reaction_loop.tick()


def session_start(filename: str) -> RawEvent:
    """Build the start hook of a session whose transcript is a fixture.

    Returns:
        The hook raw event.

    """
    path = FIXTURES / filename
    return hook(
        {"hook_event_name": "SessionStart", "transcript_path": str(path), "cwd": str(path.parent)},
        "audit-session-start",
    )


def hook(document: dict[str, JsonValue], raw_event_id: str) -> RawEvent:
    """Build one hook delivery of the fixture session.

    Returns:
        The hook raw event.

    """
    return raw_event(
        {"session_id": SESSION_ID, **document},
        harness=CLAUDE_CODE_HARNESS,
        source_type=HOOK_SOURCE,
        raw_event_id=raw_event_id,
    )


def transcript(filename: str) -> list[RawEvent]:
    """Read transcript records with their real file and byte positions.

    A restarted daemon reads the file again to find the prompt of an answer.

    Returns:
        The raw events of the records in file order.

    """
    path = FIXTURES / filename
    recorded: list[RawEvent] = []
    position = 0
    for line in path.read_bytes().splitlines(keepends=True):
        recorded.append(_record(path, line, position))
        position += len(line)
    return recorded


def _record(path: Path, line: bytes, position: int) -> RawEvent:
    document = raw_event(
        json.loads(line),
        harness=CLAUDE_CODE_HARNESS,
        source_type="transcript",
        raw_event_id=f"{path.name}-{position}",
        source_position=str(position),
    )
    return replace(document, source_name=str(path))

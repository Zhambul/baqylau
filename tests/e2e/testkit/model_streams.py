# Copyright (c) 2026 Zhambyl Yermagambet
"""Join the pieces of a streamed model reply.

A stream sends a text in pieces, and one piece can end in the middle of a run
value. A stored reply has one piece for each content block, so that each run
value is in one piece.
"""

from __future__ import annotations

import itertools
import json
from types import MappingProxyType
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Iterator

type StreamEvent = dict[str, object]
type FirstDeltas = dict[tuple[object, object], StreamEvent]

DELTA_FIELDS = MappingProxyType({
    "text_delta": "text", "input_json_delta": "partial_json", "thinking_delta": "thinking",
})
STREAM_START = b"event: "


def joined_stream(reply: bytes) -> bytes:
    """Join the delta pieces of each content block into its first delta.

    Returns:
        The stream with one delta for each content block and delta type.

    """
    if not reply.startswith(STREAM_START):
        return reply
    first_deltas: FirstDeltas = {}
    # All pieces join before the first event is written again.
    events = list(_stream_events(reply))
    kept = [named for named in events if not _joined(first_deltas, named)]
    return "".join(itertools.starmap(_event_text, kept)).encode()


def _joined(first_deltas: FirstDeltas, named: tuple[str, StreamEvent]) -> bool:
    event = named[1]
    delta = event.get("delta")
    if not isinstance(delta, dict) or delta.get("type") not in DELTA_FIELDS:
        return False
    field = DELTA_FIELDS[delta["type"]]
    block = (event.get("index"), delta["type"])
    first = first_deltas.setdefault(block, delta)
    if first is delta:
        return False
    first[field] = f"{first[field]}{delta[field]}"
    return True


def _stream_events(reply: bytes) -> Iterator[tuple[str, StreamEvent]]:
    for block in reply.decode().split("\n\n"):
        fields = _fields(block)
        event_data = fields.get("data")
        if event_data is not None:
            yield fields.get("event", ""), json.loads(event_data)


def _fields(block: str) -> dict[str, str]:
    parts = [line.partition(": ") for line in block.splitlines()]
    return {name: field for name, _, field in parts}


def _event_text(name: str, event: StreamEvent) -> str:
    return f"event: {name}\ndata: {json.dumps(event)}\n\n"

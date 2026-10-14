# Copyright (c) 2026 Zhambyl Yermagambet
"""Read the token use that Claude Code writes in the transcript of its lead."""

from __future__ import annotations

import json
from contextlib import suppress
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from pathlib import Path

SYNTHETIC_MODEL = "<synthetic>"
ADVISOR_ITERATION = "advisor_message"
# The input and output tokens of each reply, by reply id.
type ReplyTokens = dict[str, tuple[int, int]]


def transcript_tokens(claude_home: Path, session_id: str) -> tuple[int, int]:
    """Return the input and output tokens of the lead of a Claude Code session.

    Claude Code writes one record for each content block of a reply, and each
    record repeats the usage of the reply. The usage lists an advisor call as a
    separate iteration that the totals of the reply do not include. So each
    reply counts once, with its advisor iterations.

    Returns:
        The input tokens and the output tokens.

    """
    replies: ReplyTokens = {}
    for path in claude_home.glob(f"projects/*/{session_id}.jsonl"):
        for line in path.read_text(encoding="utf-8").splitlines():
            # The last line can be incomplete while Claude Code writes it.
            with suppress(json.JSONDecodeError):
                record = json.loads(line)
                replies.update(_reply_tokens(record))
    input_tokens = sum(tokens[0] for tokens in replies.values())
    return input_tokens, sum(tokens[1] for tokens in replies.values())


def _reply_tokens(record: dict[str, object]) -> ReplyTokens:
    message = record.get("message")
    if record.get("type") != "assistant" or not isinstance(message, dict):
        return {}
    usage = message.get("usage")
    if not isinstance(usage, dict) or message.get("model") == SYNTHETIC_MODEL:
        return {}
    iterations = usage.get("iterations") or ()
    advisor_calls = [iteration for iteration in iterations if iteration.get("type") == ADVISOR_ITERATION]
    counted = [usage, *advisor_calls]
    return {
        str(message.get("id") or record.get("uuid")): (
            sum(int(part.get("input_tokens") or 0) for part in counted),
            sum(int(part.get("output_tokens") or 0) for part in counted),
        ),
    }

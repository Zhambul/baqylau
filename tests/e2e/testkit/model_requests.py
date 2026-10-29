# Copyright (c) 2026 Zhambyl Yermagambet
"""Give a model request its cache key.

One harness version sends different requests for one conversation, and each run
has its own temporary paths and ids. So the key is the conversation and the
request settings (`model_conversations`), and each run value in it is replaced
by the place of its first use. A stored reply keeps these places
(`model_replies`), and a hit puts in the values of the new run.
"""

from __future__ import annotations

import functools
import hashlib
import json
import re
from dataclasses import dataclass

from tests.e2e.testkit import model_conversations

# The values that each run makes again: the temporary directory of the pytest
# worker (also in the dashed form of a Claude Code project directory), the
# repository of one test, UUIDs, the subagent and background task ids of Claude
# Code, tool call ids, and the plan file name.
RUN_VALUE = re.compile(
    r"pytest-of-[^/\s\"]+/pytest-\d+(?:/popen-gw\d+)?"
    r"|pytest-of-[A-Za-z0-9.-]+?-pytest-\d+-popen-gw\d+"
    r"|baqylau-repository-[a-z0-9_-]{8}"
    r"|[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}"
    r"|\ba[0-9a-f]{16}\b"
    r"|\bb(?=[a-z]*\d)[a-z0-9]{8}\b"
    r"|\b(?:srv)?toolu_[A-Za-z0-9]+"
    r"|(?<=/plans/)[a-z]+-[a-z]+-[a-z]+(?=\.md)",
)
NOT_AN_OBJECT = "a model request is not a JSON object"


@dataclass(frozen=True)
class KeyedRequest:
    """Contain the cache key of one model request and its run values in the order of their places."""

    key: str
    run_values: tuple[bytes, ...]


def keyed_request(harness_version: str, body: bytes) -> KeyedRequest:
    """Give a model request its cache key.

    Returns:
        The key, and the run values of the request.

    Raises:
        TypeError: If the body is not a JSON object.

    """
    request = json.loads(body)
    if not isinstance(request, dict):
        raise TypeError(NOT_AN_OBJECT)
    places: dict[str, int] = {}
    keyed_text = RUN_VALUE.sub(functools.partial(_place, places), model_conversations.keyed_text(request))
    # A value that only a part outside the key names, such as the plan file in
    # the system prompt, comes after the values of the key.
    for found in RUN_VALUE.finditer(body.decode(errors="replace")):
        _place(places, found)
    digest = hashlib.sha256(f"{harness_version}\n{keyed_text}".encode()).hexdigest()
    return KeyedRequest(digest, tuple(run_value.encode() for run_value in places))


def _place(places: dict[str, int], found: re.Match[str]) -> str:
    place = places.setdefault(found.group(0), len(places))
    return f"<V{place}>"

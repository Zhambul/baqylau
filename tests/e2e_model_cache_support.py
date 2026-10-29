# Copyright (c) 2026 Zhambyl Yermagambet
"""Build the model requests, replies and caches of the model cache tests."""

from __future__ import annotations

import json
import string
from types import MappingProxyType
from typing import TYPE_CHECKING

import httpx

from tests.e2e.testkit import model_cache, model_conversations, model_upstream

if TYPE_CHECKING:
    from pathlib import Path

    from starlette.testclient import TestClient

AGENT = "claude-cli/2.1.312 (external, cli)"
FIRST_RUN = "/private/var/folders/xy/T/pytest-of-me/pytest-11/popen-gw2"
SECOND_RUN = "/private/var/folders/xy/T/pytest-of-me/pytest-12/popen-gw5"
FIRST_PLAN = "golden-inventing-oasis"
SECOND_PLAN = "sorted-chasing-marble"
SIGN_IN = "Bearer private-sign-in"
MESSAGES_ROUTE = "/anthropic/v1/messages"
PROMPT = "Read notes.txt"
PROVIDERS = MappingProxyType({"anthropic": "https://model.invalid"})
SUCCESS = 200
# The system prompt, the environment, the MCP tool, the context reminder, the
# time of the subagent, the cache marker and the metadata change from run to
# run. The rest is the conversation.
REQUEST = string.Template(
    '{"model": "claude-haiku-4-5", "max_tokens": 32000, "stream": true, '
    '"system": [{"type": "text", "text": "$system. Write the plan to $run/plans/$plan.md"}], '
    '"tools": [{"name": "Read", "description": "$system"} $mcp_tool], '
    '"metadata": {"user_id": "$run"}, '
    '"messages": ['
    '{"role": "system", "content": "# Environment: $system"}, '
    '{"role": "user", "content": ['
    '{"type": "text", "text": "<system-reminder>$context $system</system-reminder>"}, '
    '{"type": "text", "text": "$prompt in $run", "cache_control": {"type": "ephemeral"}}]}, '
    '{"role": "assistant", "content": ['
    '{"type": "thinking", "thinking": "", "signature": "$run"}, '
    '{"type": "tool_use", "id": "$tool_id", "name": "Agent", "input": {}}]}, '
    '{"role": "user", "content": [{"type": "tool_result", "tool_use_id": "$tool_id", "content": "started"}, '
    '{"type": "text", "text": "<system-reminder><status>$status</status>'
    '<duration_ms>$duration</duration_ms></system-reminder>"}]}]}',
)
MCP_TOOL = ', {"name": "mcp__browser__open", "description": "Open a page."}'
STREAM_START = (
    'event: message_start\ndata: {"type": "message_start", "message": {"id": "msg_01stored", "content": []}}\n\n'
)
STREAM_DELTA = string.Template(
    'event: content_block_delta\ndata: {"type": "content_block_delta", "index": 0, '
    '"delta": {"type": "text_delta", "text": $piece}}\n\n',
)
DATA_PREFIX = "data: "
STREAM_END = 'event: message_stop\ndata: {"type": "message_stop"}\n\n'


class FakeProvider:
    """Answer each request with one reply, and keep the requests."""

    def __init__(self, reply: bytes, status: int = SUCCESS) -> None:
        """Answer with this reply until a test changes it."""
        self.reply = reply
        self.status = status
        self.requests: list[httpx.Request] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        """Keep the request and give the reply.

        Returns:
            The reply as a stream.

        """
        self.requests.append(request)
        return httpx.Response(self.status, content=self.reply, headers={"content-type": model_upstream.STREAM_TYPE})


def model_request(run: str, plan: str, prompt: str = PROMPT, status: str = "completed") -> bytes:
    """Build a Claude Code request of one run, with the result of a subagent.

    Returns:
        The request body.

    """
    first = run == FIRST_RUN
    return REQUEST.substitute(
        run=run,
        plan=plan,
        prompt=prompt,
        status=status,
        system="Skills: none" if first else "Skills: one",
        context=model_conversations.ENVIRONMENT_STARTS[-1],
        mcp_tool=MCP_TOOL if first else "",
        tool_id="toolu_first" if first else "toolu_second",
        duration="1200" if first else "180",
    ).encode()


def stream(*pieces: str) -> bytes:
    """Build a streamed reply that sends its text in pieces.

    Returns:
        The reply body.

    """
    deltas = "".join(map(_delta, pieces))
    return f"{STREAM_START}{deltas}{STREAM_END}".encode()


def cache(directory: Path, provider: FakeProvider) -> model_cache.ModelCache:
    """Build a model cache that sends its requests to a fake provider.

    Returns:
        The model cache.

    """
    transport = httpx.MockTransport(provider)
    return model_cache.ModelCache(directory, model_upstream.Upstream(PROVIDERS, transport=transport))


def post(client: TestClient, run: str, plan: str, prompt: str = PROMPT, agent: str = AGENT) -> httpx.Response:
    """Send the Claude Code request of one run to a model cache.

    Returns:
        The reply of the cache.

    """
    reply: httpx.Response = client.post(
        MESSAGES_ROUTE,
        content=model_request(run, plan, prompt),
        headers={"user-agent": agent, "authorization": SIGN_IN},
    )
    return reply


def reply_parts(reply: bytes) -> tuple[str, str]:
    """Read the message id and the text of a streamed reply.

    Returns:
        The message id and the joined text.

    """
    lines = [line for line in reply.decode().splitlines() if line.startswith(DATA_PREFIX)]
    events = [json.loads(line.removeprefix(DATA_PREFIX)) for line in lines]
    starts = [event["message"] for event in events if "message" in event]
    texts = [event["delta"]["text"] for event in events if "delta" in event]
    return starts[0]["id"], "".join(texts)


def _delta(piece: str) -> str:
    return STREAM_DELTA.substitute(piece=json.dumps(piece))

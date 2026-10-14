# Copyright (c) 2026 Zhambyl Yermagambet
"""Read native OpenCode records whose values the plugin did not plan for."""

import json
from pathlib import Path

from domain import event_conversation, messaging, outcomes
from domain.content import TextContent
from domain.ids import ActorId, SessionId
from harness.impl.opencode2 import conversation, telemetry
from harness.impl.opencode2.records import NativeRecord
from harness.impl.opencode2.sources import OpenCodeSource
from harness.impl.opencode2.translator import OpenCodeTranslator
from harness.models.raw_events import RawEventSourceContext

GREETING = Path(__file__).parents[1] / "e2e/fixtures/audit_opencode2_greeting.jsonl"
SESSION = "session-one"
# An MCP tool can name its argument `id` and give it a number.
MCP_INPUT = json.loads('{"id": 8863, "content": ["x"]}')
MCP_CALL = json.loads(
    '{"id": "evt_mcp_call", "type": "session.tool.called",'
    ' "data": {"sessionID": "session-one", "id": "call_mcp", "input": {"id": 8863, "content": ["x"]}}}',
)
INPUT_TOKENS = 1648
OUTPUT_TOKENS = 355
REASONING_TOKENS = 1444
ERROR_TEXT = "Upstream request failed"


def test_unknown_tool_input_keeps_the_log(tmp_path: Path) -> None:
    """Read a log in which a tool that Baqylau does not know has its own input.

    A record that the reader refused stopped every later line of the session
    log, and each later read failed on the same line.
    """
    lines = GREETING.read_text().splitlines()
    log = _log_with_mcp_call(tmp_path, lines)

    observations = OpenCodeSource(_context(log)).read(None)

    assert len(observations) == len(lines) + 1
    assert all(OpenCodeTranslator().translate(observation) for observation in observations)


def test_usage_output_includes_reasoning_tokens() -> None:
    """Count reasoning tokens as output tokens, as Codex and Claude Code do.

    OpenCode reports reasoning apart from output. In real steps the reasoning
    was larger than the output, so the feed did not show most of the tokens.
    """
    tokens = {"input": INPUT_TOKENS, "output": OUTPUT_TOKENS, "reasoning": REASONING_TOKENS}
    usage = _native("session.usage.updated", tokens=tokens)

    reported = telemetry.payloads(usage)[0].tokens

    assert reported.output_tokens == OUTPUT_TOKENS + REASONING_TOKENS
    assert reported.input_tokens == INPUT_TOKENS


def test_failed_turn_shows_its_error() -> None:
    """Show why a provider failed a turn, before the failed finish.

    The feed showed the prompt and a finished turn, with no answer and no
    reason. Codex shows the error text in a system message.
    """
    ended = _native("session.execution.succeeded", error={"type": "provider.auth", "message": ERROR_TEXT})
    failed_event = ended.event.model_copy(update={"type": "session.execution.failed"})
    failed = ended.model_copy(update={"event": failed_event})

    message, finished = conversation.payloads(failed)

    assert isinstance(message, event_conversation.MessageCreated)
    assert (message.role, message.content) == (messaging.MessageRole.SYSTEM, TextContent(ERROR_TEXT))
    assert finished == event_conversation.TurnFinished(None, outcomes.Outcome.FAILED)


def _context(log: Path) -> RawEventSourceContext:
    lead = ActorId(f"{SESSION}:lead")
    return RawEventSourceContext(
        session_id=SessionId(SESSION),
        lead_actor_id=lead,
        actor_id=lead,
        parent_actor_id=None,
        source_reference=str(log),
    )


def _log_with_mcp_call(directory: Path, lines: list[str]) -> Path:
    called = json.loads(lines[1])
    called.update(event=MCP_CALL, tool={"name": "hn_get_item", "input": MCP_INPUT})
    saved = list(lines)
    saved.insert(1, json.dumps(called))
    log = directory / f"{SESSION}.jsonl"
    log.write_text("".join(f"{line}\n" for line in saved))
    return log


def _native(event_type: str, **changes: object) -> NativeRecord:
    marker = f'"{event_type}"'
    lines = GREETING.read_text().splitlines()
    line = next(saved for saved in lines if marker in saved)
    record = json.loads(line)
    record["event"]["data"].update(changes)
    return NativeRecord.model_validate(record)

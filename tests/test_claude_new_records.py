# Copyright (c) 2026 Zhambyl Yermagambet
"""Check the Claude Code 2.1.300 and 2.1.301 records that the strict models refused.

The records come from a live session of 2026-10-15. Its subagent sidecar
stopped every source of the session, and each assistant reply failed its
translation, so the feed lost the conversation.
"""

from domain.content import MediaType, TextContent
from domain.event_conversation import MessageCreated
from harness.impl.claude_code.canonical import record_documents
from harness.impl.claude_code.canonical.translator import ClaudeCanonicalTranslator
from harness.models.raw_events import RawEvent
from tests.harness_names import CLAUDE_CODE_HARNESS
from tests.plugin_tests.support_events import payloads, raw_event
from tests.plugin_tests.support_values import JsonValue

TYPE = "type"
TEXT = "text"
REPLY = "The reply"


def test_a_sidecar_launched_with_defaults_is_read() -> None:
    """Read the sidecar of a subagent that Claude Code started with its defaults."""
    sidecar = record_documents.AgentMetaFile.model_validate({
        "agentType": "general-purpose",
        "launchedWithDefaults": True,
        "description": "Research Postgres/Cassandra MCP servers",
        "toolUseId": "toolu_01RCo4Axcvj1Vzp9WNF4mcXZ",
        "spawnDepth": 1,
        "requestShape": "background",
        "requestNonInteractive": True,
    })

    assert sidecar.launched_with_defaults is True


def test_a_finished_subagent_sidecar_is_read() -> None:
    """Read the sidecar that Claude Code 2.1.301 writes again when its subagent ends."""
    sidecar = record_documents.AgentMetaFile.model_validate({
        "agentType": "general-purpose",
        "description": "Inspect activity",
        "toolUseId": "toolu_01Y43fn5qbAnsGthsVYzc2Bt",
        "spawnDepth": 1,
        "finished": True,
    })

    assert sidecar.finished is True


def test_a_reply_from_a_new_region_is_shown() -> None:
    """Keep the text of a reply that names its request and a new server region.

    The usage region was always "not_available" before `"global"`, and
    `requestRef` is new on each assistant record.
    """
    translation = ClaudeCanonicalTranslator().translate(
        _transcript_event(
            {
                TYPE: "assistant",
                "requestRef": "cd4e4cd5-bb6d-4e08-ba56-a85f7d10a648",
                "message": {
                    "role": "assistant",
                    "content": [{TYPE: TEXT, TEXT: REPLY}],
                    "usage": {"input_tokens": 2, "output_tokens": 3, "inference_geo": "global"},
                },
            },
        ),
    )

    messages = payloads(translation, MessageCreated)
    assert [message.payload.content for message in messages] == [TextContent(REPLY, MediaType.TEXT_MARKDOWN)]


def test_a_request_blob_with_a_new_tool_is_read() -> None:
    """Read the request record that names a tool that became available.

    It gives no fact, but a refused record shows as a failed translation.
    """
    translation = ClaudeCanonicalTranslator().translate(
        _transcript_event(
            {
                TYPE: "api-request-blob",
                "hash": "2c1751307ab6c8180bb92bf3dd37cb3e84556b6a0f8b36deb136420279673c08",
                "message": {
                    "role": "system",
                    "content": [
                        {TYPE: TEXT, TEXT: "SessionStart hook success"},
                        {TYPE: "tool_addition", "tool": {TYPE: "tool_reference", "name": "advisor"}},
                    ],
                    "output_config": {"effort": "xhigh"},
                },
            },
        ),
    )

    assert translation.decision != "translation_failed"


def _transcript_event(document: JsonValue) -> RawEvent:
    return raw_event(
        document,
        harness=CLAUDE_CODE_HARNESS,
        source_type="transcript",
        raw_event_id="claude-2-1-300",
    )

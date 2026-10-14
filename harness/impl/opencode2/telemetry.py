# Copyright (c) 2026 Zhambyl Yermagambet
"""Translate the running usage total of each native session."""

from domain.event_telemetry import UsageReported
from domain.usage import TokenUsage, UsageScope
from harness.impl.opencode2.records import NativeRecord

USAGE_UPDATED = "session.usage.updated"


def payloads(native_record: NativeRecord) -> tuple[UsageReported, ...]:
    """Read the usage total of a native session.

    OpenCode2 sends the total after each model call of the session. A
    compaction and a title call have no steps, so only the total includes
    them.

    Returns:
        One usage total, or no usage for another event.

    """
    details = native_record.event.details
    tokens = details.tokens
    if native_record.event.type != USAGE_UPDATED or tokens is None:
        return ()
    return (
        UsageReported(
            UsageScope.SESSION,
            native_record.session.id,
            None,
            None,
            TokenUsage(
                input_tokens=tokens.input,
                # OpenCode reports reasoning apart from output. The other
                # harnesses count it as output.
                output_tokens=tokens.output + tokens.reasoning,
                cache_read_tokens=tokens.cache.read,
                cache_write_tokens=tokens.cache.write,
            ),
            cumulative=True,
            cost_in_usd=details.cost,
        ),
    )

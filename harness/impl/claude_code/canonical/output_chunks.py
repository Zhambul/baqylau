# Copyright (c) 2026 Zhambyl Yermagambet
"""Give a chunk of the copy of one captured call's own output as a `shell.call_progressed` fact.

The copy has the call's offset in its file name (call_copy_paths.py). Its
output is not in Claude Code's result, so a chunk of it is never stale.
"""

from __future__ import annotations

import base64

from domain import event_shell_calls, outcomes, records as domain_records
from harness.impl.claude_code import call_copy_paths
from harness.impl.claude_code.canonical import support
from harness.models import directives, raw_event_builders, raw_events
from repository.mapper.documents import StoredDocumentError, decode_document

MALFORMED_CALL_OUTPUT = "malformed call output"


def call_output(raw_event: raw_events.RawEvent) -> raw_events.TranslationResult | None:
    """Translate a chunk of a call copy.

    Returns:
        The call fact, or None for a chunk of another file.

    Raises:
        TranslationError: If the chunk is not a stored output chunk.

    """
    call_offset = call_copy_paths.call_offset_of(raw_event.source_name)
    if call_offset is None:
        return None
    try:
        chunk = decode_document(directives.ShellOutputChunk, raw_event.payload)
    except (StoredDocumentError, TypeError, ValueError) as error:
        raise raw_events.TranslationError(MALFORMED_CALL_OUTPUT) from error
    try:
        content = base64.b64decode(chunk.content_base64, validate=True)
    except ValueError as error:
        raise raw_events.TranslationError(MALFORMED_CALL_OUTPUT) from error
    return _translated(raw_event, chunk, call_offset, content)


def _translated(
    raw_event: raw_events.RawEvent, chunk: directives.ShellOutputChunk, call_offset: int, content: bytes,
) -> raw_events.TranslationResult:
    text = support.content(content.decode("utf-8", errors="replace"))
    progress = event_shell_calls.ShellCallProgressed(
        chunk.shell_id, call_offset, chunk.ordinal, text, outcomes.OutputMode.APPEND,
    )
    draft = raw_event_builders.CanonicalEventDraft(
        "shell", str(chunk.shell_id), f"call:{call_offset}:{chunk.ordinal}", progress,
    )
    decision = domain_records.RecordedTranslationDecision.TRANSLATED
    return raw_events.TranslationResult((support.event(raw_event, draft),), decision)

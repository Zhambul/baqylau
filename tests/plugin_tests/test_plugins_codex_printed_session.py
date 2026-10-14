# Copyright (c) 2026 Zhambyl Yermagambet
"""Codex code-mode exec that prints its process id after its output."""

from domain.event_shell import ShellBackgrounded, ShellProgressed
from harness.impl.codex.canonical.translator import CodexCanonicalTranslator
from harness.models.raw_events import TranslationResult
from tests.harness_names import CODEX_HARNESS
from tests.plugin_tests import vocabulary as fixture
from tests.plugin_tests.support_events import raw_event
from tests.plugin_tests.support_values import JsonValue

START_CALL = "call-start"
POLL_CALL = "call-poll"
START_SCRIPT = (
    'const r = await tools.exec_command({cmd: "make e2e", yield_time_ms: 1000});\n'
    "text(r.output);\n"
    "if (r.session_id) text(`SESSION_ID=${r.session_id}`);\n"
)
POLL_SCRIPT = 'const r = await tools.write_stdin({session_id: 57150, chars: ""});\ntext(r.output);\n'


def test_printed_process_id_keeps_the_shell_open() -> None:
    """Keep a yielded shell open when the script prints its id after the output.

    The id is on its own labeled line, so the whole output is not the id. The
    process still runs, and a later poll continues the same shell.
    """
    _, started, _, polled = _translated(
        _call(START_CALL, START_SCRIPT),
        _output(START_CALL, "building...\n", "SESSION_ID=57150"),
        _call(POLL_CALL, POLL_SCRIPT),
        _output(POLL_CALL, "built.\n"),
    )

    assert [type(event.payload) for event in started.canonical_events] == [ShellBackgrounded]
    progressed = [event.payload for event in polled.canonical_events if isinstance(event.payload, ShellProgressed)]
    assert [str(payload.shell_id) for payload in progressed] == [START_CALL]


def _call(call_id: str, script: str) -> dict[str, JsonValue]:
    return {
        fixture.TYPE_FIELD: fixture.CUSTOM_TOOL_CALL_ID,
        fixture.NAME_FIELD: fixture.EXEC,
        fixture.CALL_ID_FIELD: call_id,
        fixture.INPUT_FIELD: script,
    }


def _output(call_id: str, *texts: str) -> dict[str, JsonValue]:
    header = "Script completed\nWall time 1.3 seconds\nOutput:\n"
    return {
        fixture.TYPE_FIELD: fixture.CUSTOM_TOOL_CALL_OUTPUT_ID,
        fixture.CALL_ID_FIELD: call_id,
        fixture.OUTPUT_FIELD: [{fixture.TYPE_FIELD: "input_text", "text": text} for text in (header, *texts)],
    }


def _translated(*payloads: dict[str, JsonValue]) -> list[TranslationResult]:
    translator = CodexCanonicalTranslator()
    return [_translate(translator, position, payload) for position, payload in enumerate(payloads)]


def _translate(translator: CodexCanonicalTranslator, position: int, payload: dict[str, JsonValue]) -> TranslationResult:
    return translator.translate(
        raw_event(
            {fixture.TYPE_FIELD: fixture.RESPONSE_ITEM, fixture.PAYLOAD_FIELD: payload},
            harness=CODEX_HARNESS,
            source_type=fixture.ROLLOUT_SOURCE,
            raw_event_id=f"rollout-{position}",
            source_position=str(position),
        ),
    )

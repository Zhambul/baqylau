# Copyright (c) 2026 Zhambyl Yermagambet
"""Check Grok deliveries that depend on the order of native events."""

from pathlib import Path

from domain import event_actor, event_shell, event_telemetry, event_work, ids, outcomes
from harness.impl.grok import gateway, install, translator
from harness.models import hooks

ROOT = "00000000-0000-4000-8000-000000000033"
CHILD = "00000000-0000-4000-8000-000000000034"


def _request(fields: str, session: str = ROOT) -> hooks.HarnessHookRequest:
    payload = f'{{"session_id":"{session}","cwd":"/work","timestamp":"2026-12-14T08:30:00Z",{fields}}}'
    return hooks.HarnessHookRequest(payload.encode(), None, None, None, None)


def test_child_before_start(tmp_path: Path) -> None:
    """Keep the original prompt when the child process starts first."""
    receiver = gateway.GrokHooks(tmp_path)
    assert not receiver.receive_hook(_request(
        '"hook_event_name":"UserPromptSubmit","subagentType":"general","promptId":"one","prompt":"read"', CHILD,
    )).raw_events
    first, second = receiver.receive_hook(_request(
        f'"hook_event_name":"SubagentStart","subagentType":"general","description":"worker","subagentId":"{CHILD}"',
    )).raw_events
    assert first.session_id == second.session_id == ROOT
    reader = translator.GrokTranslator()
    assert isinstance(reader.translate(first).canonical_events[0].payload, event_actor.ActorStarted)
    assignment = reader.translate(second).canonical_events[0].payload
    assert isinstance(assignment, event_actor.ActorAssignmentStarted)
    assert assignment.actor_name == "worker"


def test_context(tmp_path: Path) -> None:
    """Keep one record per change and discard unrelated status fields."""
    receiver = gateway.GrokHooks(tmp_path)
    status = _request('"context_window":{"context_tokens":1,"context_window_size":10},"other":"unused"')
    assert not receiver.receive_hook(_request('"context_window":{}')).raw_events
    record = receiver.receive_hook(status).raw_events[0]
    assert b"unused" not in record.payload
    event = translator.GrokTranslator().translate(record).canonical_events[0]
    assert event.payload == event_telemetry.ContextReported(1, 10, None)
    assert not receiver.receive_hook(status).raw_events


def test_permission_cancel(tmp_path: Path) -> None:
    """Resolve the permission and finish the same command on cancellation."""
    receiver = gateway.GrokHooks(tmp_path)
    records = [receiver.receive_hook(request).raw_events[0] for request in (
        _request(r'"hook_event_name":"PreToolUse","tool_name":"Shell","tool_use_id":"a\nb","tool_input":{"command":"ls"}'),
        _request('"hook_event_name":"Notification","notification_type":"permission_prompt"'),
        _request('"hook_event_name":"StopCancelled","reason":"permission_rejected"'),
    )]
    reader = translator.GrokTranslator()
    events = [event for record in records for event in reader.translate(record).canonical_events]
    assert isinstance(events[0].payload, event_shell.ShellStarted)
    assert isinstance(events[1].payload, event_work.QuestionAsked)
    assert isinstance(events[2].payload, event_work.QuestionAnswered)
    assert events[-1].payload == event_shell.ShellFinished(
        ids.ShellId("a:b"), outcomes.Outcome.CANCELLED, None, None,
    )
    replay = reader.separate_translator()
    assert events == [event for record in records for event in replay.translate(record).canonical_events]


def test_status_install(tmp_path: Path) -> None:
    """Keep a custom status command and install a new command only once."""
    config = tmp_path / "config.toml"
    install.install_status(tmp_path)
    initial = config.read_bytes()
    assert b"grok_hook.py --status" in initial
    install.install_status(tmp_path)
    assert config.read_bytes() == initial
    custom = b'[ui.status_line]\ntype = "command"\ncommand = "custom"\n'
    config.write_bytes(custom)
    install.install_status(tmp_path)
    assert config.read_bytes() == custom


def test_follow_up_stop_after_restart(tmp_path: Path) -> None:
    """Keep the same reply ID when the daemon restarts before the final Stop."""
    receiver = gateway.GrokHooks(tmp_path)
    first, tool, final = (receiver.receive_hook(request).raw_events[0] for request in (
        _request('"hook_event_name":"Stop","promptId":"one","last_assistant_message":"checked"'),
        _request('"hook_event_name":"PreToolUse","tool_name":"read_file"'),
        _request('"hook_event_name":"Stop","promptId":"one","stop_hook_active":true,"last_assistant_message":"saved"'),
    ))
    reader = translator.GrokTranslator()
    original = reader.translate(first).canonical_events[0]
    start = reader.translate(tool).canonical_events[0]
    reply, finish = reader.translate(final).canonical_events
    assert reply.turn_id == start.turn_id != original.turn_id
    assert reader.separate_translator().translate(final).canonical_events == (reply, finish)

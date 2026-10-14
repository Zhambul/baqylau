# Copyright (c) 2026 Zhambyl Yermagambet
"""Replay Codex session runs that start from a SessionStart hook."""

import json
from dataclasses import replace
from pathlib import Path

import pytest

from domain.ids import SessionId, WindowId
from engine.interpret import liveness
from engine.interpret.loop import Interpreter
from harness.models.raw_events import RawEvent
from tests.harness_names import CODEX_HARNESS
from tests.plugin_tests.support_events import raw_event
from tests.provider_graph import ProviderGraph

SESSION = SessionId("session-one")
WINDOW = WindowId("2")
FIRST_PROCESS = 999991
SECOND_PROCESS = 999992
ROLLOUT_NAME = "rollout-2026-10-13T10-00-00-session-one.jsonl"
# Codex 0.159.2 lists this model, and the closed model list of Codex did not.
NEW_MODEL = "gpt-6-luna"


def _rollout(directory: Path, model: str = "gpt-5.6-luna") -> Path:
    path = directory / ROLLOUT_NAME
    header = {
        "type": "session_meta",
        "payload": {
            "id": str(SESSION),
            "cwd": str(directory),
            "base_instructions": {"text": "You are Codex.", "provenance": {"type": "model", "model": model}},
        },
    }
    path.write_text(f"{json.dumps(header)}\n", encoding="utf-8")
    return path


def _session_start(rollout: Path, run: int, process_id: int) -> RawEvent:
    hook = raw_event(
        {
            "hook_event_name": "SessionStart",
            "session_id": str(SESSION),
            "hook_event_id": f"hook-{run}",
            "transcript_path": str(rollout),
            "cwd": str(rollout.parent),
            "source": "resume" if run > 1 else "startup",
        },
        harness=CODEX_HARNESS,
        source_type="hook",
        raw_event_id=f"codex:hook:{run}",
        source_position=f"hook-{run}",
    )
    return replace(hook, terminal_window_id=WINDOW, harness_process_id=process_id)


def _drain(application: ProviderGraph) -> None:
    interpreter = application.provider("interpreter", Interpreter)
    for _ in range(3):
        interpreter.tick()
        application.reaction_loop.tick()


def _running(application: ProviderGraph) -> list[SessionId]:
    return [session.session_id for session in application.sessions.watchable()]


# Harness limit: codex only. The run starts from a Codex SessionStart hook.
def test_rerun_in_the_same_window_runs_again(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Show a session as running again when it starts again in the same window.

    The user exits Codex and runs `codex resume` in the same kitty window. The
    second run has a new process, so it is a new run of the session.
    """
    alive = {FIRST_PROCESS}
    monkeypatch.setattr(
        liveness.ProcessProbe, "alive", lambda _probe, _identity, process_id, _name: process_id in alive,
    )
    application = ProviderGraph()
    rollout = _rollout(tmp_path)
    application.raw_events.record((_session_start(rollout, 1, FIRST_PROCESS),))
    _drain(application)
    assert _running(application) == [SESSION]
    alive.clear()
    _drain(application)
    assert not _running(application)

    alive.add(SECOND_PROCESS)
    application.raw_events.record((_session_start(rollout, 2, SECOND_PROCESS),))
    _drain(application)

    assert _running(application) == [SESSION]
    session = application.sessions.find(SESSION)
    assert session is not None
    assert session.harness_process_id == SECOND_PROCESS


# Harness limit: codex only. The model name is in the Codex rollout header.
def test_new_model_keeps_the_session(tmp_path: Path) -> None:
    """Show a session whose model is not in the model list that baqylau knows."""
    application = ProviderGraph()
    rollout = _rollout(tmp_path, NEW_MODEL)
    application.raw_events.record((_session_start(rollout, 1, FIRST_PROCESS),))
    _drain(application)

    assert application.session_data.read(SESSION) is not None

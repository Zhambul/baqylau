# Copyright (c) 2026 Zhambyl Yermagambet
"""Give each run of a Claude Code session outside a terminal window its own lifecycle facts."""

from __future__ import annotations

from dataclasses import replace

from domain import event_session
from harness.impl.claude_code.canonical.translator import ClaudeCanonicalTranslator
from tests.harness_names import CLAUDE_CODE_HARNESS
from tests.plugin_tests import vocabulary as fixture
from tests.plugin_tests.support_events import raw_event

LIFECYCLE_FACTS = (event_session.SessionStarted, event_session.SessionFinished)
FIRST_PROCESS_ID = 1001
RESUMED_PROCESS_ID = 1002


def test_windowless_rerun_starts_again() -> None:
    """Give a resumed run outside a terminal window a new start and a new finish.

    A user can exit the CLI and resume the session. When the run has no
    terminal window, its hooks still name its process. One fixed start fact for
    all runs kept the resumed session finished, so it was not watched.
    """
    translator = ClaudeCanonicalTranslator()
    first_run = _lifecycle_ids(translator, FIRST_PROCESS_ID, "startup")
    resumed_run = _lifecycle_ids(translator, RESUMED_PROCESS_ID, "resume")
    assert len(first_run) == len(resumed_run) == len(LIFECYCLE_FACTS)
    assert not set(first_run) & set(resumed_run)


def _lifecycle_ids(translator: ClaudeCanonicalTranslator, process_id: int, source: str) -> list[str]:
    lifecycle_ids: list[str] = []
    for hook_name in ("SessionStart", "SessionEnd"):
        hook = raw_event(
            {
                "hook_event_name": hook_name, "session_id": "session-one",
                "transcript_path": fixture.WORK_CLAUDE_JSONL_PATH, "cwd": fixture.WORK_PATH, "source": source,
            },
            harness=CLAUDE_CODE_HARNESS, source_type="hook", raw_event_id=f"{hook_name}-{process_id}",
            source_position=f"{hook_name}-{process_id}",
        )
        translated = translator.translate(replace(hook, terminal_window_id=None, harness_process_id=process_id))
        lifecycle_ids.extend(
            str(event.event_id) for event in translated.canonical_events if isinstance(event.payload, LIFECYCLE_FACTS)
        )
    return lifecycle_ids

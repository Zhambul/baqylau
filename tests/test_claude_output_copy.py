# Copyright (c) 2026 Zhambyl Yermagambet
"""Show the output of a Claude command one time, when its copy is read after the result."""

from __future__ import annotations

from pathlib import Path

from domain import event_shell, ids as domain_ids, outcomes, shells, work_state
from engine.interpret.output_source import ShellOutputRawEventSource
from harness.impl.claude_code import shell
from harness.impl.claude_code.canonical.translator import ClaudeCanonicalTranslator
from harness.models import raw_events
from tests.plugin_tests.support_values import text_of

SESSION = "session-one"
LEAD = domain_ids.ActorId(f"{SESSION}:lead")
CALL = "toolu_01PohN8ENS7khccCdmvq55mq"
OUTPUT = "(eval):1: no matches found: --include=*.py\n"
RESULT = (outcomes.OutputMode.REPLACE, OUTPUT.strip())
# A command and its result, as the lead transcript has them.
TRANSCRIPT = Path(__file__).parent / "e2e" / "fixtures" / "claude_command_result.jsonl"
# A command that Claude Code moved to the background at its timeout (session bef2755d).
BACKGROUNDED = Path(__file__).parent / "e2e" / "fixtures" / "claude_command_backgrounded.jsonl"
LATER_OUTPUT = "900 passed in 412.0s\n"
ENCODING = "utf-8"


def _transcript(path: Path) -> list[raw_events.RawEvent]:
    return [
        raw_events.RawEvent(
            raw_event_id=domain_ids.RawEventId(f"transcript:{position}"),
            harness=domain_ids.HarnessName("claude_code"),
            source_type="transcript",
            source_name=f"{SESSION}.jsonl",
            source_position=str(position),
            session_id=domain_ids.SessionId(SESSION),
            actor_id=LEAD,
            parent_actor_id=None,
            observed_at=1,
            encoding="jsonl",
            payload=line.encode(),
        )
        for position, line in enumerate(path.read_text(encoding=ENCODING).splitlines())
    ]


def _copy_source(
    copy_path: Path, state: shells.ShellFollowState,
) -> tuple[ShellOutputRawEventSource, tuple[raw_events.RawEvent, ...]]:
    copy_path.parent.mkdir(parents=True)
    copy_path.write_text(OUTPUT, encoding=ENCODING)
    following = shells.ShellOutputFollowing(
        session_id=domain_ids.SessionId(SESSION), shell_id=domain_ids.ShellId(CALL),
        harness=domain_ids.HarnessName("claude_code"), actor_id=LEAD, parent_actor_id=None,
        source_path=str(copy_path), chunk_source_type="foreground_output", delete_source=False,
        initial_size=0, initial_modified_at=0, wait_for_source_change=False,
        until=work_state.ShellFollowUntil.SHELL_FINISHED, state=state, created_at=1,
    )
    # A following that has output does not change its repository in this read.
    source = ShellOutputRawEventSource(following, shell_output_repository=None)  # type: ignore[arg-type]
    return source, source.read(None)


def _later_output(
    copy_path: Path, source: ShellOutputRawEventSource, first: tuple[raw_events.RawEvent, ...],
) -> tuple[raw_events.RawEvent, ...]:
    with copy_path.open("a", encoding=ENCODING) as copy:
        copy.write(LATER_OUTPUT)
    return source.read(first[-1].source_position)


def _shell_output(*observed: raw_events.RawEvent) -> list[tuple[outcomes.OutputMode, str]]:
    translator = ClaudeCanonicalTranslator()
    facts = [fact for raw_event in observed for fact in translator.translate(raw_event).canonical_events]
    return [
        (fact.payload.mode, text_of(fact.payload.content))
        for fact in facts
        if isinstance(fact.payload, event_shell.ShellProgressed)
    ]


def test_copy_after_the_result_adds_no_output(tmp_path: Path) -> None:
    """Show the output once when the copy is read after Claude Code's result.

    The result has the whole output, and the feed puts a later part of the
    copy after it. Before, most commands showed their output two times.
    """
    copy_path = shell.output_copy_folder(tmp_path) / "session" / "command.out"
    _source, chunks = _copy_source(copy_path, shells.ShellFollowState.FINISHING)
    assert _shell_output(*_transcript(TRANSCRIPT), *chunks) == [RESULT]


def test_other_output_file_is_kept(tmp_path: Path) -> None:
    """Keep output from a file that is not the copy, for example the task file of a background command."""
    _source, chunks = _copy_source(tmp_path / "tasks" / "b1.output", shells.ShellFollowState.FINISHING)
    output = _shell_output(*_transcript(TRANSCRIPT), *chunks)
    assert output == [RESULT, (outcomes.OutputMode.APPEND, OUTPUT)]


def test_copy_after_a_move_to_background_is_kept(tmp_path: Path) -> None:
    """Show the output that a command writes after it went to the background.

    The result of a command that Claude Code moved to the background has only
    a notice. The command runs on and writes its output to the copy. Before,
    each later part of the copy was dropped, so the feed showed no output
    until the command ended.
    """
    copy_path = shell.output_copy_folder(tmp_path) / "session" / "command.out"
    # The following outlives the shell that went to the background.
    source, first = _copy_source(copy_path, shells.ShellFollowState.ACTIVE)
    later = _later_output(copy_path, source, first)

    output = _shell_output(*_transcript(BACKGROUNDED), *first, *later)

    assert output[-1] == (outcomes.OutputMode.APPEND, LATER_OUTPUT)

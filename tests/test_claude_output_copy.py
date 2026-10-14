# Copyright (c) 2026 Zhambyl Yermagambet
"""Show the output of a Claude command one time, when its copy is read after the result."""

from __future__ import annotations

from pathlib import Path

from domain import event_shell, ids as domain_ids, outcomes, shells, work_state
from engine.interpret.output_source import ShellOutputRawEventSource
from harness.impl.claude_code import shell
from harness.impl.claude_code.canonical.translator import ClaudeCanonicalTranslator
from harness.models import raw_events

SESSION = "session-one"
LEAD = domain_ids.ActorId(f"{SESSION}:lead")
CALL = "toolu_01PohN8ENS7khccCdmvq55mq"
OUTPUT = "(eval):1: no matches found: --include=*.py\n"
# A command and its result, as the lead transcript has them.
TRANSCRIPT = Path(__file__).parent / "e2e" / "fixtures" / "claude_command_result.jsonl"


def _transcript_event(line: str, position: int) -> raw_events.RawEvent:
    return raw_events.RawEvent(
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


def _chunk(copy_path: Path) -> raw_events.RawEvent:
    copy_path.parent.mkdir(parents=True)
    copy_path.write_text(OUTPUT, encoding="utf-8")
    following = shells.ShellOutputFollowing(
        session_id=domain_ids.SessionId(SESSION), shell_id=domain_ids.ShellId(CALL),
        harness=domain_ids.HarnessName("claude_code"), actor_id=LEAD, parent_actor_id=None,
        source_path=str(copy_path), chunk_source_type="foreground_output", delete_source=False,
        initial_size=0, initial_modified_at=0, wait_for_source_change=False,
        until=work_state.ShellFollowUntil.SHELL_FINISHED, state=shells.ShellFollowState.FINISHING, created_at=1,
    )
    # A following that has output does not change its repository in this read.
    source = ShellOutputRawEventSource(following, shell_output_repository=None)  # type: ignore[arg-type]
    chunks = source.read(None)
    assert len(chunks) == 1
    return chunks[0]


def _output_modes(chunk: raw_events.RawEvent) -> list[outcomes.OutputMode]:
    translator = ClaudeCanonicalTranslator()
    lines = TRANSCRIPT.read_text(encoding="utf-8").splitlines()
    observed = [*map(_transcript_event, lines, range(len(lines))), chunk]
    facts = [fact for raw_event in observed for fact in translator.translate(raw_event).canonical_events]
    return [fact.payload.mode for fact in facts if isinstance(fact.payload, event_shell.ShellProgressed)]


def test_copy_after_the_result_adds_no_output(tmp_path: Path) -> None:
    """Show the output once when the copy is read after Claude Code's result.

    The result has the whole output, and the feed puts a later part of the
    copy after it. Before, most commands showed their output two times.
    """
    copy_path = shell.output_copy_folder(tmp_path) / "session" / "command.out"
    assert _output_modes(_chunk(copy_path)) == [outcomes.OutputMode.REPLACE]


def test_other_output_file_is_kept(tmp_path: Path) -> None:
    """Keep output from a file that is not the copy, for example the task file of a background command."""
    modes = _output_modes(_chunk(tmp_path / "tasks" / "b1.output"))
    assert modes == [outcomes.OutputMode.REPLACE, outcomes.OutputMode.APPEND]

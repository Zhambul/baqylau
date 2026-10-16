# Copyright (c) 2026 Zhambyl Yermagambet
"""The start of a known Codex child rollout is read one time, and not on each pass."""

from __future__ import annotations

from typing import TYPE_CHECKING

from domain import ids as domain_ids
from harness.impl.codex.canonical.source_readers import CodexRolloutRawEventSource
from harness.impl.codex.canonical.sources import CodexRawEventSources
from harness.models.session import Session

if TYPE_CHECKING:
    from pathlib import Path

    import pytest

LEAD = "01a13f55-5804-75f2-bf3a-e49193ec276b"
CHILD = "01a13f55-73de-7b12-81fe-6e88d6aa1723"
# The child starts its first turn after its fork time, 2026-10-15T11:32:00Z.
ROLLOUT = (
    '{"type":"session_meta","payload":{"session_id":"%s","id":"%s","timestamp":"2026-10-15T11:32:00.000Z",%s}}\n'
    '{"type":"event_msg","payload":{"type":"task_started","turn_id":"turn","started_at":1792063921}}\n'
)
LEAD_SOURCE = '"thread_source":"user"'
SPAWN = f'{{"parent_thread_id":"{LEAD}","depth":1}}'
CHILD_SOURCE = f'"source":{{"subagent":{{"thread_spawn":{SPAWN}}}}},"thread_source":"subagent"'
ENCODING = "utf-8"
LEAD_ACTOR = domain_ids.ActorId(f"{LEAD}:lead")


def test_known_child_is_not_read_again(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Keep the source of a known child, and do not read the start of its rollout on each pass.

    A rollout only gets new lines at its end, so the start of the child body
    does not change.
    """
    lead_path = str(_write_rollouts(tmp_path))
    session = Session(domain_ids.SessionId(LEAD), LEAD_ACTOR, lead_path, str(tmp_path))
    collection = CodexRawEventSources(str(tmp_path))
    first = collection.for_session(session)
    monkeypatch.setattr("harness.impl.codex.canonical.rollout.subagent_body_offset", _no_head_read)

    again = collection.for_session(session)

    assert again == first
    assert len(_children(first)) == 1


def _write_rollouts(tmp_path: Path) -> Path:
    day = tmp_path / "sessions" / "2026" / "10" / "15"
    day.mkdir(parents=True)
    lead_path = day / f"rollout-2026-10-15T19-32-00-{LEAD}.jsonl"
    lead_path.write_text(ROLLOUT % (LEAD, LEAD, LEAD_SOURCE), encoding=ENCODING)
    child_path = day / f"rollout-2026-10-15T19-32-01-{CHILD}.jsonl"
    child_path.write_text(ROLLOUT % (LEAD, CHILD, CHILD_SOURCE), encoding=ENCODING)
    return lead_path


def _children(sources: tuple[object, ...]) -> list[CodexRolloutRawEventSource]:
    rollouts = [source for source in sources if isinstance(source, CodexRolloutRawEventSource)]
    return [source for source in rollouts if source.child_body_position]


def _no_head_read(_path: str) -> int:
    message = "the source read the start of a known child rollout again"
    raise AssertionError(message)

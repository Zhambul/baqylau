# Copyright (c) 2026 Zhambyl Yermagambet
"""Read no meta from a refused sidecar in the teammate scan and the child translation.

Before, the refusal left these readers too: the teammate scan raised, and the
child translation failed, so the subagent never became an actor.
"""

from __future__ import annotations

import json
from dataclasses import replace
from typing import TYPE_CHECKING

from domain import event_actor, ids as domain_ids
from harness.impl.claude_code.canonical import message_child_session, records, transcript_teammates
from harness.impl.claude_code.ids import ClaudeCodeActorId
from tests import claude_sidecar_support as files
from tests.harness_names import CLAUDE_CODE_HARNESS
from tests.plugin_tests.support_events import raw_event

if TYPE_CHECKING:
    from pathlib import Path


def test_refused_teammate_sidecar_gives_no_name(tmp_path: Path) -> None:
    """Read no teammate name from a refused sidecar."""
    lead = files.write_lead(tmp_path, "")
    files.write_child(tmp_path, files.REFUSED_ACTOR, "", files.REFUSED_TEAMMATE_META)

    teammate = transcript_teammates.teammate_meta(str(lead), ClaudeCodeActorId(files.REFUSED_ACTOR))

    assert teammate.name is None
    assert transcript_teammates.teammate_actor_id(str(lead), "builder") is None


def test_refused_child_sidecar_starts_actor(tmp_path: Path) -> None:
    """Start the child actor with no name when the model refuses its sidecar."""
    child_path = files.write_child(tmp_path, files.REFUSED_ACTOR, files.CHILD_PROMPT, files.REFUSED_META)
    first_line = replace(
        raw_event(
            json.loads(files.CHILD_PROMPT),
            harness=CLAUDE_CODE_HARNESS,
            source_type="child_transcript",
            raw_event_id="refused-child",
        ),
        source_name=str(child_path),
        actor_id=domain_ids.ActorId(files.REFUSED_ACTOR),
        parent_actor_id=files.LEAD_ACTOR_ID,
    )

    events = message_child_session.child_session_events(
        first_line, records.TranscriptDocument.model_validate_json(files.CHILD_PROMPT),
    )

    assert [type(event.payload) for event in events] == [event_actor.ActorStarted]

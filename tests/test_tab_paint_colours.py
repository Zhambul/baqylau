# Copyright (c) 2026 Zhambyl Yermagambet
"""The tab painter sends a colour only when the colour of the tab changes.

Thinking and working have the same colour, and so do executing and waiting for
a background command. A change between them sent the same colour to kitty
again, after one more kitty window read.
"""

from __future__ import annotations

from domain import actor_state, lifecycle, messaging
from terminal import tabs
from tests import canonical_sessiondata_paint_support as paint_support, canonical_sessiondata_values as session_values

SESSION = session_values.SESSION
LEAD = session_values.LEAD
Status = actor_state.ActorStatus


def _lead(status: Status | None) -> actor_state.ActorFacts:
    return actor_state.ActorFacts(
        SESSION, LEAD, messaging.ActorRole.LEAD, "lead", lifecycle.LifecycleState.RUNNING, status=status,
    )


def _paints(statuses: tuple[Status | None, ...]) -> list[str]:
    recording = paint_support.RecordingTabs()
    painter = tabs.TabColorPainter(recording, paint_support.FixedSessions(LEAD))
    for status in statuses:
        painter.applied(SESSION, (_lead(status),))
    return [action for action, _colour in recording.painted]


def test_same_colour_paints_once() -> None:
    """A change between two statuses of one colour sends no paint; a new colour and a finish do."""
    paints = _paints((
        Status.THINKING, Status.WORKING, Status.THINKING,
        Status.EXECUTING, Status.AWAITING_BACKGROUND, Status.EXECUTING,
        Status.AWAITING_RESPONSE, None, None,
    ))
    assert len(paints) == 4  # noqa: PLR2004 -- Purple, blue, green, then the clear.
    assert paints[-1] == "clear"

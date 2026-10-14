# Copyright (c) 2026 Zhambyl Yermagambet
"""The scoreboard clock carries the lead's active time forward from the lead's own record.

A frame carries only the actor rows that changed. A frame with only an entry,
or only a child actor, does not make the lead's record newer, so the clock
must not go back to the lead's old value.
"""

from __future__ import annotations

import time
from typing import TYPE_CHECKING

from tests import client_test_models, test_client_loading

if TYPE_CHECKING:
    import pytest

LEAD = client_test_models.LEAD_ACTOR_ID_TEXT
ACTIVE_SECONDS = 100.0
WAIT_SECONDS = 30.0


def _lead(active_seconds: float) -> dict[str, client_test_models.JsonValue]:
    return {"actor_id": LEAD, "statistics": {"active_seconds": active_seconds, "active": True}}


def _snapshot() -> dict[str, client_test_models.JsonValue]:
    session: dict[str, client_test_models.JsonValue] = {"session_id": "s", "lead_actor_id": LEAD}
    return {"cursor": 1, "session": session, "actors": [_lead(ACTIVE_SECONDS)]}


def test_frame_without_lead_keeps_the_clock(monkeypatch: pytest.MonkeyPatch) -> None:
    """A frame with only a shell chunk keeps the time that passed since the lead's record."""
    now = [1000.0]
    monkeypatch.setattr(time, "monotonic", lambda: now[0])
    model = test_client_loading.load_shared("_model").SessionModel()
    statistics = test_client_loading.load_shared("_render_statistics")
    model.apply_snapshot(_snapshot())
    now[0] += WAIT_SECONDS
    chunk = client_test_models.lead_pane_entry("2", "shell_output", {
        "shell_id": "sh", "stream": "output", "mode": "append", "content": {"text": "x\n"},
    })

    model.apply_frame({"entries": [chunk]})

    assert statistics.session_statistics(model).active_seconds == ACTIVE_SECONDS + WAIT_SECONDS


def test_a_new_lead_record_restarts_the_carry(monkeypatch: pytest.MonkeyPatch) -> None:
    """A frame with the lead's record shows the daemon's new value, with no old time added."""
    now = [1000.0]
    monkeypatch.setattr(time, "monotonic", lambda: now[0])
    model = test_client_loading.load_shared("_model").SessionModel()
    statistics = test_client_loading.load_shared("_render_statistics")
    model.apply_snapshot(_snapshot())
    now[0] += WAIT_SECONDS

    model.apply_frame({"actors": [_lead(ACTIVE_SECONDS + WAIT_SECONDS)]})

    assert statistics.session_statistics(model).active_seconds == ACTIVE_SECONDS + WAIT_SECONDS

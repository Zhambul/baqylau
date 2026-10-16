# Copyright (c) 2026 Zhambyl Yermagambet
"""Tell when the scoreboard clock shows another time, so that a scoreboard sleeps until then."""

from __future__ import annotations

from typing import TYPE_CHECKING

from _render_numbers import duration_change_in
from _render_statistics import session_statistics

if TYPE_CHECKING:
    from _model import SessionModel


def clock_change_in(model: SessionModel) -> float | None:
    """Return the seconds until the scoreboard clock shows another time.

    Returns:
        The seconds, or None when the clock of the lead does not run.

    """
    lead = model.lead()
    if lead is None or not lead.statistics.active:
        return None
    return duration_change_in(session_statistics(model).active_seconds)

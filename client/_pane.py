# Copyright (c) 2026 Zhambyl Yermagambet
"""Hold one session pane: one model, and its two views.

The pane paints the mirror on its own terminal, and the scoreboard on each
terminal that a scoreboard program sent (`_pane_scoreboards.py`).
"""

import _handoff
import _model
import _pane_rendering
import _pane_scoreboards
import _pane_signals
import _pane_state


class Pane(_pane_rendering.PaneRendering, _pane_signals.PaneSignals, _pane_state.PaneState):
    """Hold state for one terminal-pane connection."""

    def __init__(
        self,
        session_id: str,
        sections: _pane_scoreboards.SectionsFactory,
        alarm: _pane_signals.Alarm = _pane_signals.no_alarm,
    ) -> None:
        """Initialize the object.

        `sections` makes the extension sections of one view kind: the mirror,
        or one scoreboard screen.
        """
        self.session_id = session_id
        self.sections = sections(_pane_signals.MIRROR_KIND)
        self.scoreboards = _pane_scoreboards.Scoreboards(sections)
        # One SIGALRM after the seconds; zero seconds stops it. The alarm paints
        # a burst of frames once, and it ticks the scoreboard.
        self.alarm = alarm
        self.model = _model.SessionModel()
        self.width = _pane_rendering.terminal_width()
        self._busy = False
        self._repaint = False
        self._widest = 0
        self._opened = _handoff.opened(session_id, _pane_signals.MIRROR_KIND)
        self._frames_due = False
        self._mirror_due = False
        self._mirror_whole = False
        self._input_due = False
        self._publish_due = False
        self._written = _pane_rendering.NOTHING_WRITTEN

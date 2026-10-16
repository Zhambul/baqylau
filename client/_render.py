# Copyright (c) 2026 Zhambyl Yermagambet
"""Export terminal mirror rendering."""

from _render_clock import clock_change_in as clock_change_in
from _render_compose import (
    MIRROR_HEADER_ROWS as MIRROR_HEADER_ROWS,
    copy_targets as copy_targets,
    mirror as mirror,
    mirror_rows as mirror_rows,
    mirror_screen as mirror_screen,
)
from _render_feed import MirrorRows as MirrorRows
from _render_scoreboard import scoreboard as scoreboard
from _render_styles import COPY_SCHEME as COPY_SCHEME, RESET as RESET, VIEW_SCHEME as VIEW_SCHEME
from _render_wrap import whole_screen as whole_screen

# Copyright (c) 2026 Zhambyl Yermagambet
"""A pane row is never wider than the pane, also for wide characters and long file lines."""

from __future__ import annotations

import re

import pytest
import wcwidth

from tests import test_client_loading

SESSION_ID = "3f2a9c1e-5b7d-4e8f-9a0b-1c2d3e4f5a6b"
WIDE_NAME = "◈ 山田太郎"
SCORE_WIDTH = 50
FILE_WIDTH = 40
WARNING = "\u26a0\ufe0f"
FAMILY = "\U0001f468\u200d\U0001f469\u200d\U0001f467"
FLAG = "\U0001f1f0\U0001f1ff"
EMOJI_COLUMNS = 2
ROW_TEXT = f"{WARNING} Warning: {WARNING} tests pass but {WARNING} lint fails in two files today"
TWO_COLUMN_EMOJI = (WARNING, "\u2714\ufe0f", FAMILY, "\U0001f44d\U0001f3fd", FLAG)
_STYLE = re.compile(r"\x1b\[[0-9;]*m|\x1b\]8;;[^\x1b]*\x1b\\")


def _printed(row: str) -> str:
    return _STYLE.sub("", row)


def _width(row: str) -> int:
    return int(test_client_loading.load_shared("_render_width").text_width(_printed(row)))


def test_scoreboard_drops_a_wide_part() -> None:
    """A part with wide characters that does not fit is not shown, and not cut in the middle."""
    scoreboard = test_client_loading.load_shared("_render_scoreboard")
    styles = test_client_loading.load_shared("_render_styles")
    part = styles._ScorePart  # noqa: SLF001 -- Build the scoreboard parts.
    parts = [part(SESSION_ID, styles.PRIMARY_TEXT), part(WIDE_NAME, styles.MUTED)]

    painted = _printed("".join(scoreboard._row("⬡", parts, SCORE_WIDTH)))  # noqa: SLF001 -- Paint one scoreboard row.

    assert SESSION_ID in painted
    assert "山" not in painted


def test_long_file_line_is_cut_at_the_pane_width() -> None:
    """A source line wider than the pane is cut, so the terminal does not fold it under the line numbers."""
    files = test_client_loading.load_shared("_render_files")

    painted = files._content_rows("x" * 100, "read", FILE_WIDTH)  # noqa: SLF001 -- Paint the file content rows.

    assert [_width(row) for row in painted] == [FILE_WIDTH]


@pytest.mark.parametrize("text", TWO_COLUMN_EMOJI)
def test_emoji_width_is_the_kitty_width(text: str) -> None:
    """Count an emoji sequence as kitty shows it.

    kitty makes the cell before U+FE0F two columns wide, and shows a ZWJ
    sequence, a skin tone and a flag in one cell of two columns.
    """
    assert test_client_loading.load_shared("_render_width").text_width(text) == EMOJI_COLUMNS


def test_cut_keeps_an_emoji_sequence_whole() -> None:
    """A cut does not put the second half of an emoji sequence on the next row."""
    width_module = test_client_loading.load_shared("_render_width")
    text = f"{WARNING}{FAMILY}x"

    assert width_module.cut(text, 3) == len(WARNING)
    assert width_module.cut(text, 4) == len(WARNING) + len(FAMILY)


def test_row_with_emoji_fits_the_pane() -> None:
    """A wrapped row with VS16 emoji is not wider than the pane, so kitty does not fold it."""
    rows_module = test_client_loading.load_shared("_render_rows")
    styles = test_client_loading.load_shared("_render_styles")
    options = rows_module._RowOptions(background=styles.DIM)  # noqa: SLF001 -- A background fills each row to the end.

    rows = rows_module.rows([styles.Span(ROW_TEXT)], FILE_WIDTH, options)

    painted = [_printed(row) for row in rows]
    # wcwidth uses the cell rules of kitty, so it measures what kitty shows.
    assert max(wcwidth.width(row) for row in painted) <= FILE_WIDTH
    assert "".join(painted).count(WARNING) == ROW_TEXT.count(WARNING)

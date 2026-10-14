# Copyright (c) 2026 Zhambyl Yermagambet
"""A line feed in a table cell or column name does not hide the later cells or names.

An aligned row is one terminal row. A line feed in a cell or a column name
broke the row in two, and the pane kept only the first part, so the later
cells or column names did not show.
"""

from __future__ import annotations

import re

from tests import test_client_loading

ANSI = re.compile(r"\x1b\[[0-9;]*m|\x1b\]8;;[^\x1b]*\x1b\\")
WIDTH = 80


def _painted_table(columns: list[str], first_cell: str) -> str:
    terminal = test_client_loading.load_shared("_model_terminal")
    blocks = test_client_loading.load_shared("_render_extension_blocks")
    table = {
        "kind": "table", "block_id": "t", "columns": columns,
        "rows": [{"item_id": "r1", "cells": [
            {"spans": [{"text": first_cell}]},
            {"spans": [{"text": "FAILED", "tone": "error"}]},
        ]}],
    }
    document = terminal.TerminalViewDocument.model_validate({"title": "Builds", "blocks": [table]})
    return ANSI.sub("", "\n".join(blocks.view_rows(document, WIDTH)))


def test_table_cell_line_feed_keeps_the_row() -> None:
    """The cell text shows on one row, and the next cell of the row follows it."""
    painted = _painted_table(["job", "state"], "lint\nstep 2")

    assert re.search(r"lint step 2\s+FAILED", painted)


def test_column_line_feed_keeps_later_names() -> None:
    """A column name shows on one row, and the name of the next column follows it."""
    painted = _painted_table(["build\njob", "state"], "lint")

    assert re.search(r"build job\s+state", painted), painted

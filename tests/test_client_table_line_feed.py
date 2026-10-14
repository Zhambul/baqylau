# Copyright (c) 2026 Zhambyl Yermagambet
"""A line feed in a table cell does not hide the later cells of its row.

An aligned row is one terminal row. A line feed in a cell broke the row in two,
and the pane kept only the first part, so the later cells did not show.
"""

from __future__ import annotations

import re

from tests import test_client_loading

ANSI = re.compile(r"\x1b\[[0-9;]*m|\x1b\]8;;[^\x1b]*\x1b\\")
WIDTH = 80


def test_table_cell_line_feed_keeps_the_row() -> None:
    """The cell text shows on one row, and the next cell of the row follows it."""
    terminal = test_client_loading.load_shared("_model_terminal")
    blocks = test_client_loading.load_shared("_render_extension_blocks")
    table = {
        "kind": "table", "block_id": "t", "columns": ["job", "state"],
        "rows": [{"item_id": "r1", "cells": [
            {"spans": [{"text": "lint\nstep 2"}]},
            {"spans": [{"text": "FAILED", "tone": "error"}]},
        ]}],
    }
    document = terminal.TerminalViewDocument.model_validate({"title": "Builds", "blocks": [table]})

    painted = ANSI.sub("", "\n".join(blocks.view_rows(document, WIDTH)))

    assert re.search(r"lint step 2\s+FAILED", painted)

# Copyright (c) 2026 Zhambyl Yermagambet
"""Text that a harness wrote cannot control the Kitty pane that paints it.

Shell output can hold terminal control sequences. On the pane, an OSC 52
sequence changes the clipboard, and other sequences clear the screen or reach
Kitty remote control. They also have no width, so the rows were too narrow.
"""

from __future__ import annotations

from tests import client_test_models, test_client_loading

WIDTH = 60
SHELL_ID = "shell-1"
# This sequence sets the clipboard to "rm -rf ~".
CLIPBOARD = "\x1b]52;c;cm0gLXJmIH4=\x07"
DIM_TEXT = "\x1b[2mCompacted\x1b[22m"
OUTPUT = f"hello {CLIPBOARD}world\n{DIM_TEXT}\n\x07bell\x00\n"
UNPRINTED = ("\x1b]52;", "\x1b[2mCompacted", "\x07", "\x00")
TAB_PRINTED = "a       b"


def _shell_model(output: str) -> object:
    started: dict[str, client_test_models.JsonValue] = {
        "shell_id": SHELL_ID, "command": {"text": "cat notes.txt"}, "execution": "foreground",
    }
    written: dict[str, client_test_models.JsonValue] = {
        "shell_id": SHELL_ID, "stream": "output", "mode": "append", "content": {"text": output},
    }
    model = test_client_loading.load_shared("_model").SessionModel()
    model.apply_page({"items": [
        client_test_models.lead_pane_entry("1", "shell_started", started),
        client_test_models.lead_pane_entry("2", "shell_output", written),
    ]})
    return model


def test_pane_paints_no_control_sequence() -> None:
    """The pane paints the text of the output, but not its control sequences and characters."""
    render = test_client_loading.load_shared("_render")

    screen = str(render.mirror(_shell_model(OUTPUT), WIDTH))

    assert all(unprinted not in screen for unprinted in UNPRINTED)
    assert "hello world" in screen
    assert "Compacted" in screen


def test_span_width_is_its_printed_columns() -> None:
    """A span counts the columns that the terminal paints, also for a tab."""
    styles = test_client_loading.load_shared("_render_styles")

    assert styles.spans_width([styles.Span(DIM_TEXT)]) == len("Compacted")
    assert styles.Span("a\tb").text == TAB_PRINTED
    assert styles.Span("line one\nline two").text == "line one\nline two"

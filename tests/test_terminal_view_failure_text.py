# Copyright (c) 2026 Zhambyl Yermagambet
"""Keep the text of a failed presenter out of the host error.

The audit stores the whole exception chain, so the host error of a failed view
must not chain the error of the worker.
"""

from __future__ import annotations

import traceback

import pytest

from extensions import presentation_snapshots, terminal_presentation, terminal_views
from tests.extension_host import registry_fixture
from tests.test_terminal_sections import OWNER, SCOPE, VIEWPORT, Snapshots, package

PRESENTER_TEXT = "the fixture view fails"


def test_failed_view_error_holds_no_worker_text() -> None:
    """The broken fixture view fails with its own text; the host error does not hold that text."""
    reads = Snapshots()
    snapshots = presentation_snapshots.PresentationSnapshots(reads, reads, registry_fixture.query_authority())
    selection = terminal_presentation.ViewSelection(OWNER, f"{OWNER}.broken", SCOPE, VIEWPORT)

    with pytest.raises(terminal_views.TerminalViewFailedError) as caught:
        terminal_presentation.present_view((package(),), snapshots, selection)

    assert PRESENTER_TEXT not in "".join(traceback.format_exception(caught.value))

# Copyright (c) 2026 Zhambyl Yermagambet
"""Paint the tab of a new session also when its first paint comes before its window tag.

The pane thread tags the window of a new session. The engine paints the tab at
the end of its drain, and that can come first. Then the paint finds no tagged
window and fails. The painter must try again at the next lead change, and must
not keep the status as painted.
"""

from tests import tab_paint_support as support


def test_paint_before_the_tag_is_tried_again() -> None:
    """The idle colour shows at the next lead change after the pane thread tags the window."""
    case = support.HeldPaneCase.started()
    assert case.widths.reached.wait(support.WAIT_SECONDS)
    case.paint_idle_lead()
    case.release()
    assert not case.painted_windows()

    case.paint_idle_lead()

    assert case.painted_windows() == [support.WINDOW]

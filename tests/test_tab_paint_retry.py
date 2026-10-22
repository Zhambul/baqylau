# Copyright (c) 2026 Zhambyl Yermagambet
"""Paint the tab of a new session also when its first paint comes before its window tag.

The pane thread tags the window of a new session. The engine paints the tab at
the end of its drain, and that can come first. Then the paint finds no tagged
window and fails. The pane thread must paint the colour after it tags the
window: a resumed session can end its last turn before the tag, and then no
later change of the lead comes (live e2e, four parallel workers: the tab of a
resumed session kept no colour for 120 s).
"""

from tests import tab_paint_support as support


def test_paint_before_the_tag_shows_after_the_tag() -> None:
    """The idle colour shows when the pane thread tags the window, with no later lead change."""
    case = support.HeldPaneCase.started()
    assert case.widths.reached.wait(support.WAIT_SECONDS)
    case.paint_idle_lead()
    assert not case.painted_windows()

    case.release()

    assert case.painted_windows() == [support.WINDOW]


def test_tag_paints_no_shown_colour_again() -> None:
    """A tag paints nothing when the tab already shows the colour."""
    case = support.HeldPaneCase.started()
    assert case.widths.reached.wait(support.WAIT_SECONDS)
    case.release()
    case.paint_idle_lead()

    case.painter.window_tagged(support.SESSION)

    assert case.painted_windows() == [support.WINDOW]

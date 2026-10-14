# Copyright (c) 2026 Zhambyl Yermagambet
"""Check the kitty tab requests that kitty reads in a different way than the caller means."""

from __future__ import annotations

from typing import TYPE_CHECKING

from terminal.impl.kitty.plugin import kitty_plugin
from terminal.models.tabs import TabOpenRequest, TabRenameRequest
from terminal.models.values import WindowId
from tests.terminal_contract_remote import FakeRemote

if TYPE_CHECKING:
    from pathlib import Path

DASH_TITLE = "-v flag breaks the pane"


def test_tab_into_a_missing_directory_is_refused(tmp_path: Path) -> None:
    """Do not ask kitty to open a tab in a directory that does not exist.

    kitty does not refuse a bad working directory: the program starts in the
    working directory of kitty. A typo then starts an agent in the home folder.
    """
    remote = FakeRemote(printed="7")
    missing = tmp_path / "projcet-typo"
    request = TabOpenRequest(str(missing), ("claude",), "")

    opened = kitty_plugin(remote).tabs.open_tab(request)

    assert not opened.succeeded
    assert opened.reason == f"the working directory does not exist: {missing}"
    assert not remote.calls


def test_dash_title_is_not_an_option() -> None:
    """Send a title that starts with "-" as the title.

    kitten reads "-v flag" as an unknown option when no "--" comes before it,
    so the tab keeps its old title.
    """
    remote = FakeRemote()

    kitty_plugin(remote).tabs.rename_tab(TabRenameRequest(WindowId("7"), DASH_TITLE))

    assert remote.calls[-1][-2:] == ("--", DASH_TITLE)

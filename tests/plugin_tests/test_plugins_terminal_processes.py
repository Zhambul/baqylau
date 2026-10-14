# Copyright (c) 2026 Zhambyl Yermagambet
"""Terminal window process tests."""

from __future__ import annotations

from typing import TYPE_CHECKING
from unittest.mock import Mock

import psutil

from terminal import processes
from terminal.impl.kitty import metadata as kitty_metadata, remote_text, remote_tree
from terminal.models.values import TabId, WindowId, WindowInfo, WindowProcess

if TYPE_CHECKING:
    import pytest

PROGRAM_PROCESS_ID = 100
SERVER_PROCESS_ID = 200
ROOT_PROCESS_ID = 1
CHILD_PROCESS_ID = 2
GRANDCHILD_PROCESS_ID = 3
UNKNOWN_PROCESS_ID = 9


def test_sample_skips_unreadable_process(monkeypatch: pytest.MonkeyPatch) -> None:
    """Skip one protected process and keep the readable process tree."""
    unreadable = Mock()
    unreadable.as_dict.side_effect = SystemError("protected process")
    readable = Mock()
    readable.as_dict.return_value = {
        "pid": CHILD_PROCESS_ID,
        "ppid": ROOT_PROCESS_ID,
        "cmdline": ["child"],
    }
    monkeypatch.setattr(psutil, "process_iter", lambda: iter((unreadable, readable)))

    sampled = processes.ProcessTree.sample()

    assert sampled.descendants(ROOT_PROCESS_ID) == (WindowProcess(CHILD_PROCESS_ID, ("child",)),)


def test_kitty_window_reports_only_its_program(monkeypatch: pytest.MonkeyPatch) -> None:
    """Read no process table for a window list.

    Each loop of the daemon lists the windows several times each second, and a
    read of the whole process table took 349 ms on a busy machine.
    """
    monkeypatch.setattr(psutil, "process_iter", Mock(side_effect=AssertionError("the process table was read")))
    tab = remote_tree.KittyTab(id=1, windows=[_opencode_window()])
    remote = Mock()
    remote.ls.return_value = [remote_tree.KittyOSWindow(tabs=[tab])]

    window = kitty_metadata.KittyMetadata(remote).windows()[0]

    assert [process.process_id for process in window.processes] == [PROGRAM_PROCESS_ID]


def test_kitty_adds_the_child_process_on_demand(monkeypatch: pytest.MonkeyPatch) -> None:
    """Report the process that speaks for the session when a reader asks for it.

    Kitty names the program it started. OpenCode2 starts its native server as a
    child, and that child is the process that reports. A window that hides it
    cannot be attached to its own session.
    """
    server = WindowProcess(SERVER_PROCESS_ID, ("/lib/opencode2.exe", "serve"))
    process_tree = processes.ProcessTree({PROGRAM_PROCESS_ID: (server,)})
    monkeypatch.setattr(processes.ProcessTree, "sample", Mock(return_value=process_tree))
    window = WindowInfo(
        window_id=WindowId("7"),
        tab_id=TabId("1"),
        tags={},
        columns=0,
        lines=0,
        is_first_in_tab=True,
        tab_is_active=True,
        tab_is_focused=True,
        processes=kitty_metadata.window_processes(_opencode_window()),
    )

    hosting = kitty_metadata.KittyMetadata(Mock()).with_descendants((window,))[0]

    assert [process.process_id for process in hosting.processes] == [PROGRAM_PROCESS_ID, SERVER_PROCESS_ID]


def test_hosted_names_each_process_once() -> None:
    """Keep a reported child once when the terminal names it and its parent."""
    shell = WindowProcess(CHILD_PROCESS_ID, ("zsh",))
    process_tree = processes.ProcessTree({ROOT_PROCESS_ID: (shell,)})

    hosted = process_tree.hosted((WindowProcess(ROOT_PROCESS_ID, ("kitty",)), shell))

    assert [process.process_id for process in hosted] == [ROOT_PROCESS_ID, CHILD_PROCESS_ID]


def _opencode_window() -> remote_tree.KittyWindowInfo:
    return remote_tree.KittyWindowInfo(
        id=7,
        foreground_processes=[
            remote_tree.KittyProcess(pid=PROGRAM_PROCESS_ID, cmdline=["/bin/opencode2", "--standalone"]),
        ],
    )


def test_process_tree_reads_every_depth_once() -> None:
    """Read a whole branch, and read a process that names itself only once."""
    process_tree = processes.ProcessTree({
        ROOT_PROCESS_ID: (WindowProcess(CHILD_PROCESS_ID, ("child",)),),
        CHILD_PROCESS_ID: (
            WindowProcess(GRANDCHILD_PROCESS_ID, ("grandchild",)),
            WindowProcess(ROOT_PROCESS_ID, ("loop",)),
        ),
    })

    below = process_tree.descendants(ROOT_PROCESS_ID)

    assert [process.process_id for process in below] == [CHILD_PROCESS_ID, GRANDCHILD_PROCESS_ID]
    assert process_tree.descendants(None) == ()
    assert process_tree.descendants(UNKNOWN_PROCESS_ID) == ()


def test_kitty_paste_writes_one_paste() -> None:
    """Write the marks of the paste here, so no empty paste follows the text.

    Kitty closes `--bracketed-paste` with a second, empty paste. OpenCode2 reads
    the clipboard of the person for a paste that carries nothing, and the prompt
    then holds what the person last copied.
    """
    assert remote_text.text_payload("one", bracketed=True) == b"\x1b[200~one\x1b[201~"
    assert remote_text.text_payload("one", bracketed=False) == b"one"

# Copyright (c) 2026 Zhambyl Yermagambet
"""A click wakes the live pane, and only the pane that holds the lock writes its pid.

The pane wrote the pane document only when its copy targets changed, and only
shell folds make copy targets. So in a session with file edits and no shell, a
click on a file line found no pid and did not expand the file. A pane that did
not hold the lock also wrote its pid, so a click could wake the wrong pane, or
the pid of a pane that was gone.
"""

from __future__ import annotations

import tempfile
from typing import TYPE_CHECKING

from tests import client_test_models, test_client_loading

if TYPE_CHECKING:
    import pytest

paths = test_client_loading.load_shared("_handoff_paths")
storage = test_client_loading.load_shared("_handoff_storage")
documents = test_client_loading.load_shared("_handoff_documents")
WIDTH = 80
SESSION = "session-file-only"
KIND = "mirror"
OTHER_PANE_PID = 999_999


class _NoSections:
    """Give the pane no extension sections, and ask the daemon nothing."""

    def current(self, _width: int) -> object:
        """Return no sections.

        Returns:
            An empty sections reply.

        """
        return test_client_loading.load_shared("_model_terminal").PaneSectionsReply()


def _file_pane(monkeypatch: pytest.MonkeyPatch, tmp_path: object) -> object:
    """Make a mirror pane of a session with one file edit and no shell, with its own lock.

    Returns:
        The pane.

    """
    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path))
    monkeypatch.setenv("COLUMNS", str(WIDTH))
    lock = test_client_loading.load_shared("_handoff_lock")
    monkeypatch.setattr(lock, "pane_lock", lock.PaneLock())
    pane = test_client_loading.load_shared("_pane").Pane(SESSION, lambda _kind: _NoSections())
    pane.model.apply_page({"items": [
        client_test_models.lead_pane_entry("1", "file", {
            "path": "app.py", "action": "edit", "content": {"text": "+print('hi')\n"},
        }),
    ]})
    return pane


def test_file_click_wakes_a_pane_with_no_shell(
    monkeypatch: pytest.MonkeyPatch, tmp_path: object, capsys: pytest.CaptureFixture[str],
) -> None:
    """The click handler finds the pid of the pane that holds the lock, and signals it."""
    handoff = test_client_loading.load_shared("_handoff")
    pane = _file_pane(monkeypatch, tmp_path)
    assert handoff.hold(SESSION, KIND)
    pane.paint()  # type: ignore[attr-defined]
    assert "baqylau-view://" in capsys.readouterr().out
    signalled: list[int] = []
    monkeypatch.setattr(handoff.os, "kill", lambda pid, _number: signalled.append(pid))

    handoff.toggle(SESSION, KIND, "1")

    assert handoff.wake(SESSION, KIND)
    assert signalled == [handoff.os.getpid()]


def test_second_pane_keeps_the_holder_pid(
    monkeypatch: pytest.MonkeyPatch, tmp_path: object, capsys: pytest.CaptureFixture[str],
) -> None:
    """A second pane of the session keeps the document of the pane that holds the lock."""
    pane = _file_pane(monkeypatch, tmp_path)
    pane.model.apply_page({"items": [  # type: ignore[attr-defined]
        client_test_models.lead_pane_entry("2", "shell_started", {
            "shell_id": "sh-1", "command": {"text": "make"}, "execution": "foreground",
        }),
        client_test_models.lead_pane_entry("3", "shell_output", {
            "shell_id": "sh-1", "stream": "output", "mode": "append", "content": {"text": "445 passed\n"},
        }),
    ]})
    pane_path = paths.handoff_paths.pane_path(SESSION, KIND)
    holder = documents.PaneDocument(pid=OTHER_PANE_PID, targets={})
    storage.write_document(pane_path, holder)

    pane.paint()  # type: ignore[attr-defined]
    capsys.readouterr()

    assert storage.read_document(pane_path, documents.PaneDocument) == holder

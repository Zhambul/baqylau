# Copyright (c) 2026 Zhambyl Yermagambet
"""A mirror writes its copy targets only when a click wakes it.

A busy mirror wrote its whole pane document at each paint that changed a copy
target: about 1 MB each second, and 1.5 GB in two days for one pane. A copy
click now wakes the pane that holds the lock, the pane writes the copy targets
of its model, and the click reads them.
"""

from __future__ import annotations

import tempfile

import pytest

from tests import client_test_models, test_client_loading

paths = test_client_loading.load_shared("_handoff_paths")
storage = test_client_loading.load_shared("_handoff_storage")
documents = test_client_loading.load_shared("_handoff_documents")
WIDTH = 80
SESSION = "session-copy-targets"
KIND = "mirror"
SHELL_ID = "sh-1"
TEXT = "text"
COMMAND = "make"
OUTPUT = "445 passed\n"
OUTPUT_TARGET = f"sh:{SHELL_ID}:out"
OTHER_PANE_PID = 999_999


class _NoSections:
    """Give the pane no extension sections, and ask the daemon nothing."""

    def current(self, _width: int) -> object:
        """Return no sections.

        Returns:
            An empty sections reply.

        """
        return test_client_loading.load_shared("_model_terminal").PaneSectionsReply()


def _shell_pane(monkeypatch: pytest.MonkeyPatch, tmp_path: object) -> object:
    """Make the mirror pane that holds the lock, with one command and its output.

    Returns:
        The pane.

    """
    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path))
    monkeypatch.setenv("COLUMNS", str(WIDTH))
    lock = test_client_loading.load_shared("_handoff_lock")
    monkeypatch.setattr(lock, "pane_lock", lock.PaneLock())
    pane = test_client_loading.load_shared("_pane").Pane(SESSION, lambda _kind: _NoSections())
    assert test_client_loading.load_shared("_handoff").hold(SESSION, KIND)
    pane.model.apply_page({"items": [
        client_test_models.lead_pane_entry("1", "shell_started", {
            "shell_id": SHELL_ID, "command": {TEXT: COMMAND}, "execution": "foreground",
        }),
        client_test_models.lead_pane_entry("2", "shell_output", {
            "shell_id": SHELL_ID, "stream": "output", "mode": "append", "content": {TEXT: OUTPUT},
        }),
    ]})
    return pane


def _targets() -> dict[str, str]:
    found = storage.read_document(paths.handoff_paths.pane_path(SESSION, KIND), documents.PaneDocument)
    assert found is not None
    return dict(found.targets)


def test_paint_writes_no_copy_targets(
    monkeypatch: pytest.MonkeyPatch, tmp_path: object, capsys: pytest.CaptureFixture[str],
) -> None:
    """A paint does not write the pane document."""
    pane = _shell_pane(monkeypatch, tmp_path)
    version = storage.document_version(paths.handoff_paths.pane_path(SESSION, KIND))

    for _ in range(3):
        pane.resized()  # type: ignore[attr-defined]
    capsys.readouterr()

    assert storage.document_version(paths.handoff_paths.pane_path(SESSION, KIND)) == version
    assert not _targets()


def test_woken_pane_writes_its_copy_targets(
    monkeypatch: pytest.MonkeyPatch, tmp_path: object, capsys: pytest.CaptureFixture[str],
) -> None:
    """A wake makes the pane write the copy targets of its model; a wake during an update writes after it."""
    pane = _shell_pane(monkeypatch, tmp_path)
    pane._busy = True  # type: ignore[attr-defined]  # noqa: SLF001 -- A frame update is in progress.

    pane.woken()  # type: ignore[attr-defined]
    assert not _targets()

    pane._busy = False  # type: ignore[attr-defined]  # noqa: SLF001 -- The frame update ends.
    pane.deferred_repaint()  # type: ignore[attr-defined]
    capsys.readouterr()
    assert _targets() == {f"sh:{SHELL_ID}:cmd": COMMAND, OUTPUT_TARGET: OUTPUT}


def test_copy_click_reads_the_targets_of_its_wake(
    monkeypatch: pytest.MonkeyPatch, tmp_path: object, capsys: pytest.CaptureFixture[str],
) -> None:
    """A copy click wakes the pane that holds the lock, and copies the text that the pane writes then."""
    handoff = test_client_loading.load_shared("_handoff")
    pane = _shell_pane(monkeypatch, tmp_path)
    pane.paint()  # type: ignore[attr-defined]
    monkeypatch.setattr(handoff.os, "kill", lambda _pid, _number: pane.woken())  # type: ignore[attr-defined]

    assert handoff.target(SESSION, KIND, OUTPUT_TARGET) == OUTPUT
    capsys.readouterr()


def test_click_with_no_pane_reads_last_targets(monkeypatch: pytest.MonkeyPatch, tmp_path: object) -> None:
    """With no pane to wake, a copy click reads the last pane document at once."""
    handoff = test_client_loading.load_shared("_handoff")
    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path))
    storage.write_document(
        paths.handoff_paths.pane_path(SESSION, KIND),
        documents.PaneDocument(pid=OTHER_PANE_PID, targets={OUTPUT_TARGET: OUTPUT}),
    )
    monkeypatch.setattr(storage.time, "sleep", lambda _seconds: pytest.fail("with no pane, a click waits for none"))

    assert handoff.target(SESSION, KIND, OUTPUT_TARGET) == OUTPUT

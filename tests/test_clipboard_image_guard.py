# Copyright (c) 2026 Zhambyl Yermagambet
"""Check clipboard guard commands without touching the system clipboard."""

from unittest.mock import Mock, call

import pytest

from harness.impl.claude_code.controls import clipboard_image


def test_image_guard_uses_system_applescript(monkeypatch: pytest.MonkeyPatch) -> None:
    """Read the clipboard format and set an image aside with system AppleScript only."""
    monkeypatch.setattr("harness.impl.claude_code.controls.clipboard_image.platform.system", lambda: "Darwin")
    run = Mock(return_value=Mock(stdout="PNGf"))
    monkeypatch.setattr("harness.impl.claude_code.controls.clipboard_image.subprocess.run", run)
    with clipboard_image.image_set_aside() as set_aside:
        assert set_aside
    assert run.call_args_list[0] == call(
        ["/usr/bin/osascript", "-e", "clipboard info"],
        capture_output=True, check=False, text=True, timeout=2,
    )
    programs = {arguments.args[0][0] for arguments in run.call_args_list}
    assert programs == {"/usr/bin/osascript"}


def test_image_guard_skips_other_platforms(monkeypatch: pytest.MonkeyPatch) -> None:
    """Do not start AppleScript on a non-macOS platform."""
    monkeypatch.setattr("harness.impl.claude_code.controls.clipboard_image.platform.system", lambda: "Linux")
    run = Mock()
    monkeypatch.setattr("harness.impl.claude_code.controls.clipboard_image.subprocess.run", run)
    with clipboard_image.image_set_aside() as set_aside:
        assert not set_aside
    run.assert_not_called()


def test_image_comes_back_after_the_control(monkeypatch: pytest.MonkeyPatch) -> None:
    """Put a clipboard image back after a control types its text.

    Claude Code attaches a clipboard image to a pasted message, so the image
    must not be in the clipboard while a control types. The user copied that
    image, and each control from the dashboard deleted it.
    """
    monkeypatch.setattr("harness.impl.claude_code.controls.clipboard_image.platform.system", lambda: "Darwin")
    run = Mock(return_value=Mock(stdout="«class PNGf», 48213", returncode=0))
    monkeypatch.setattr("harness.impl.claude_code.controls.clipboard_image.subprocess.run", run)

    with clipboard_image.image_set_aside() as set_aside:
        scripts_during_control = [" ".join(arguments.args[0]) for arguments in run.call_args_list]

    scripts = [" ".join(arguments.args[0]) for arguments in run.call_args_list]
    assert set_aside
    assert 'set the clipboard to ""' in scripts_during_control[-1]
    assert "write (the clipboard as «class PNGf»)" in scripts_during_control[-1]
    assert "set the clipboard to (read" in scripts[-1]

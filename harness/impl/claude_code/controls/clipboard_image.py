# Copyright (c) 2026 Zhambyl Yermagambet
"""Claude Code's macOS clipboard-image guard."""

from __future__ import annotations

import platform
import subprocess  # noqa: S404 -- Use macOS AppleScript for the clipboard-image guard.
import tempfile
from contextlib import contextmanager
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Iterator

IMAGE_FLAVORS = ("PNGf", "TIFF", "8BPS", "jp2", "GIF", "JPEG", "picture")
OSASCRIPT = "/usr/bin/osascript"


def has_image() -> bool:
    # A runtime platform query keeps the non-macOS branch type-checkable on
    # Linux; mypy folds `sys.platform` and otherwise declares the real body
    # unreachable in the Ubuntu CI job.
    """Return true if image.

    Returns:
        True if image.

    """
    if platform.system() != "Darwin":
        return False
    try:
        result = subprocess.run(  # noqa: S603 -- System AppleScript with a fixed script, without a shell.
            [OSASCRIPT, "-e", "clipboard info"],
            capture_output=True,
            check=False,
            text=True,
            timeout=2,
        )
    except (OSError, subprocess.SubprocessError):
        return False
    return any(flavor in (result.stdout or "") for flavor in IMAGE_FLAVORS)


@contextmanager
def image_set_aside() -> Iterator[bool]:
    """Keep a clipboard image out of the clipboard while a control types text.

    Claude Code attaches a clipboard image to a pasted message. The image goes
    to a temporary file, and it comes back to the clipboard after the control.

    Yields:
        True when the clipboard had an image.

    """
    if not has_image():
        yield False
        return
    with tempfile.TemporaryDirectory(prefix="baqylau-clipboard-") as directory:
        image = Path(directory) / "image.png"
        saved = _run_script(
            f'set target to open for access (POSIX file "{image}") with write permission',
            "write (the clipboard as «class PNGf») to target",
            "close access target",
            'set the clipboard to ""',
        )
        if not saved:
            _run_script('set the clipboard to ""')
        try:
            yield True
        finally:
            if saved:
                _run_script(f'set the clipboard to (read (POSIX file "{image}") as «class PNGf»)')


def _run_script(*lines: str) -> bool:
    arguments = [OSASCRIPT]
    for line in lines:
        arguments.extend(("-e", line))
    try:
        subprocess.run(  # noqa: S603 -- System AppleScript with our own script lines, without a shell.
            arguments, capture_output=True, timeout=2, check=True,
        )
    except (OSError, subprocess.SubprocessError):
        return False
    return True

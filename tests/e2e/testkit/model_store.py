# Copyright (c) 2026 Zhambyl Yermagambet
"""Keep the stored model replies of each harness version in a directory.

Each harness version has its own directory, and the store keeps the last two.
So an update of the harness during a run does not remove the replies of the
other version, and the replies of old versions do not fill the disk.
"""

from __future__ import annotations

import json
import os
import shutil
import threading
from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from pathlib import Path

KEPT_VERSIONS = 2
TEXT_ENCODING = "utf-8"


@dataclass(frozen=True)
class StoredReply:
    """Contain one stored reply with a place for each run value of its request."""

    content_type: str
    template: bytes


def entry_path(directory: Path, harness_version: str, key: str) -> Path:
    """Return the file of one stored reply.

    Returns:
        The file in the directory of the harness version, for example `claude-cli/2.1.312`.

    """
    return directory / harness_version / key[:2] / f"{key}.json"


def read(entry: Path) -> StoredReply | None:
    """Read one stored reply.

    Returns:
        The stored reply, or None when the store does not have it.

    """
    try:
        document = json.loads(entry.read_text(encoding=TEXT_ENCODING))
    except (OSError, ValueError):
        return None
    return StoredReply(document["content_type"], document["template"].encode())


def write(entry: Path, reply: StoredReply) -> None:
    """Store one reply, and remove the replies of old versions when the version is new."""
    version_directory = entry.parent.parent
    new_version = not version_directory.exists()
    entry.parent.mkdir(parents=True, exist_ok=True)
    # Each worker writes its own file and then puts it in place, so a reader
    # never reads a part of a reply.
    temporary = entry.with_suffix(f".{os.getpid()}.{threading.get_ident()}.tmp")
    document = {"content_type": reply.content_type, "template": reply.template.decode()}
    temporary.write_text(json.dumps(document), encoding=TEXT_ENCODING)
    temporary.replace(entry)
    os.utime(version_directory)
    if new_version:
        _remove_old_versions(version_directory.parent)


def forget(entries: list[Path]) -> None:
    """Remove stored replies."""
    for entry in entries:
        entry.unlink(missing_ok=True)


def _remove_old_versions(harness_directory: Path) -> None:
    versions = sorted(harness_directory.iterdir(), key=_modified_at, reverse=True)
    for old_version in versions[KEPT_VERSIONS:]:
        shutil.rmtree(old_version, ignore_errors=True)


def _modified_at(version_directory: Path) -> float:
    return version_directory.stat().st_mtime

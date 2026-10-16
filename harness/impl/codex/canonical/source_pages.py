# Copyright (c) 2026 Zhambyl Yermagambet
"""Find the files of a Codex session: its first rollout and its later history pages."""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING

from harness.impl.codex.canonical.source_catalog import codex_session_id

if TYPE_CHECKING:
    from collections.abc import Iterable

    from harness.impl.codex.canonical.source_catalog import RolloutCatalog
    from harness.impl.codex.ids_session_types import CodexSessionId


def session_pages(rollout_paths: Iterable[str], session_id: CodexSessionId) -> tuple[str, ...]:
    """Return the later history pages of a Codex session, in read order.

    Codex 0.156 continues a session in a new file after a rewind. The file is
    named `<session id>_<page id>` and starts from the rewind point, so each
    page is read after the ones before it. The `sessions` row keeps the first
    file, so each reader of the session also reads these pages.

    Returns:
        The page paths, sorted by file name.

    """
    prefix = f"{session_id}_"
    # The name of a page has the prefix, so a path without it is not a page.
    # This text test is much faster than the name pattern.
    named = (path for path in rollout_paths if prefix in path)
    pages = (path for path in named if codex_session_id(path).startswith(prefix))
    return tuple(sorted(pages, key=lambda path: Path(path).name))


def session_files(rollout_catalog: RolloutCatalog, source_reference: str) -> tuple[str, ...]:
    """Return the first rollout file of a session and its later history pages.

    Returns:
        The paths in read order.

    """
    return (source_reference, *session_pages(rollout_catalog.paths(), codex_session_id(source_reference)))

# Copyright (c) 2026 Zhambyl Yermagambet
"""Read and write terminal handoff documents."""

from __future__ import annotations

import contextlib
import os
import pathlib
import time

from pydantic import BaseModel, ValidationError

# How often a reader looks again for a new document.
POLL_SECONDS = 0.01


def read_document[DocumentT: BaseModel](path: str, model: type[DocumentT]) -> DocumentT | None:
    """Read one valid document, or return nothing.

    Returns:
        The validated document, or None if reading or validation fails.

    """
    try:
        return model.model_validate_json(pathlib.Path(path).read_bytes())
    except (OSError, ValidationError):
        return None


def document_version(path: str) -> tuple[int, int] | None:
    """Name the version of a document: a replace makes a new file.

    Returns:
        The file number and change time, or None when there is no document.

    """
    try:
        status = pathlib.Path(path).stat()
    except OSError:
        return None
    return status.st_ino, status.st_mtime_ns


def wait_for_change(path: str, version: tuple[int, int] | None, seconds: float) -> None:
    """Wait until the document is not at the version, or for at most the seconds."""
    deadline = time.monotonic() + seconds
    while document_version(path) == version and time.monotonic() < deadline:
        time.sleep(POLL_SECONDS)


def write_document(path: str, document: BaseModel) -> None:
    """Write one document with an atomic replace."""
    temporary_path = f"{path}.{os.getpid()}.tmp"
    try:
        _replace_document(temporary_path, path, document)
    except OSError:
        with contextlib.suppress(OSError):
            pathlib.Path(temporary_path).unlink()


def _replace_document(temporary_path: str, path: str, document: BaseModel) -> None:
    pathlib.Path(temporary_path).write_text(document.model_dump_json(), encoding="utf-8")
    pathlib.Path(temporary_path).replace(path)

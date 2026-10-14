# Copyright (c) 2026 Zhambyl Yermagambet
"""Check that a failed daemon start or stop is audited as a crash."""

from __future__ import annotations

import asyncio
import contextlib
import os
import signal
import socket
import sqlite3
from typing import TYPE_CHECKING

from api import app as web_app, server
from app import injection
from core import data

if TYPE_CHECKING:
    import pytest

STOP_DELAY_SECONDS = 0.3
CRASH_ROWS = ("crash", "dashboard serve")


def _audited() -> tuple[str, ...]:
    """Read the audit rows that a daemon run wrote.

    Returns:
        The end of each dashboard stream, then the function of each error.

    """
    with contextlib.closing(sqlite3.connect(data.audit_database_path())) as connection:
        rows = connection.execute(
            "SELECT end_reason FROM streams WHERE kind='dashboard' UNION ALL SELECT func FROM errors",
        ).fetchall()
    return tuple(row[0] for row in rows)


def _run_daemon() -> int:
    with contextlib.ExitStack() as cleanup:
        cleanup.callback(signal.signal, signal.SIGTERM, signal.getsignal(signal.SIGTERM))
        bound = cleanup.enter_context(contextlib.closing(socket.create_server(("127.0.0.1", 0))))
        return server.run_server(bound, injection.registry())


class _WorkersThatDoNotStart:
    def __init__(self, _instances: injection.Instances) -> None:
        """Take the provider graph, as the real workers do."""

    def __enter__(self) -> None:
        message = "main.db was written by schema version 3, this build expects 4"
        raise RuntimeError(message)

    def __exit__(self, *_exception: object) -> None:
        """Release nothing: the start failed."""


class _WorkersThatDoNotStop(_WorkersThatDoNotStart):
    def __enter__(self) -> None:
        asyncio.get_running_loop().call_later(STOP_DELAY_SECONDS, os.kill, os.getpid(), signal.SIGTERM)

    def __exit__(self, *_exception: object) -> None:
        message = "daemon worker did not stop: baqylau-engine"
        raise RuntimeError(message)


def test_a_failed_start_is_audited_as_a_crash(monkeypatch: pytest.MonkeyPatch) -> None:
    """Uvicorn logs a failed start and exits; the runner still audits it.

    Uvicorn raises SystemExit, which is not an Exception, so the stream row
    stayed open and no error row was written.
    """
    monkeypatch.setattr(web_app, "background_workers", _WorkersThatDoNotStart)
    assert (_run_daemon(), _audited()) == (1, CRASH_ROWS)


def test_a_failed_stop_is_audited_as_a_crash(monkeypatch: pytest.MonkeyPatch) -> None:
    """Uvicorn only logs a failed stop; the runner audits it and ends with an error code."""
    monkeypatch.setattr(web_app, "background_workers", _WorkersThatDoNotStop)
    assert (_run_daemon(), _audited()) == (1, CRASH_ROWS)

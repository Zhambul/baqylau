# Copyright (c) 2026 Zhambyl Yermagambet
"""Check the open-file limit of the dashboard daemon."""

from __future__ import annotations

import resource

import pytest

from dashboard import cli_server

LAUNCHD_SOFT_LIMIT = 256


@pytest.mark.parametrize(
    ("hard_limit", "expected"),
    [(resource.RLIM_INFINITY, cli_server.OPEN_FILE_LIMIT), (512, 512)],
    ids=["no hard limit", "low hard limit"],
)
def test_daemon_raises_launchd_open_file_limit(
    monkeypatch: pytest.MonkeyPatch,
    hard_limit: int,
    expected: int,
) -> None:
    """Raise the soft limit that launchd gives the daemon.

    The daemon keeps one descriptor for each watched file and each database
    connection. It used 215 of the 256 descriptors that launchd gives.
    """
    limits = [(LAUNCHD_SOFT_LIMIT, hard_limit)]
    monkeypatch.setattr(resource, "getrlimit", lambda _kind: limits[-1])
    monkeypatch.setattr(resource, "setrlimit", lambda _kind, limit_pair: limits.append(limit_pair))

    cli_server.raise_open_file_limit()

    assert limits[-1] == (expected, hard_limit)

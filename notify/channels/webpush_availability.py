# Copyright (c) 2026 Zhambyl Yermagambet
"""Own Web Push availability."""

from __future__ import annotations

from functools import cache


# The crypto backend loads on the first check, not when the daemon starts:
# a daemon with no push subscriber does not need it. The installed packages do
# not change while the process runs, so one check is correct for its life.
@cache
def enabled() -> bool:
    """Return the enabled.

    Whether Web Push can be sent at all (the crypto backend is importable).
        False makes the whole feature invisible: `/api/push/config` reports it off
        and the Notifier never tries to send.

    Returns:
        Enabled.

    """
    try:
        from notify.channels import webpush_crypto  # noqa: PLC0415 -- Load on the first check; see the note above.
    except ImportError:  # pragma: no cover - optional dependency
        return False
    return webpush_crypto.AESGCM is not None

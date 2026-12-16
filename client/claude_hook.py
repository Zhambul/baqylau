#!/usr/bin/env python3
# Copyright (c) 2026 Zhambyl Yermagambet
"""Ship one Claude Code hook delivery to the daemon and print the reply.

~/.claude/settings.json names THIS FILE, once per hook event, and a harness
captures that path at session start and caches it for the process lifetime — so
the name is a published API. Add a new path first, repoint the config, and
remove the old file only once those sessions have ended. The installer
(`harness/impl/claude_code/install.py`) writes that config: only the events
that baqylau reads, and `python -I -S`, because this process imports only the
standard library. The harness waits for this process, so it imports only what
it uses: `_daemon_post.py`, not `http.client`, and no `pathlib` or `typing`
(tests/test_client_hook_post.py).

It reads its stdin, stamps the flat values only this process can observe, POSTs
the exact bytes and writes back whatever comes. It parses nothing, decides
nothing and records nothing: `harness/impl/claude_code/hooks/gateway.py` says
what the delivery meant. A daemon that does not answer means this hook did
nothing, which is why every failure here is silence and exit 0 — a hook must
never fail its harness.
"""

from __future__ import annotations

import contextlib
import os
import sys

# My own directory. `pathlib` costs about 4 ms in a hook process.
sys.path.insert(
    0,
    os.path.dirname(os.path.realpath(__file__)),  # noqa: PTH120
)

import _daemon_post
import _http

HARNESS = "claude_code"


def main() -> None:
    """Run the command."""
    # Grok also runs hooks from Claude settings. Its own hook sends the event.
    if os.environ.get("GROK_HOOK_EVENT") or os.environ.get(_http.INTERNAL_MODEL_VARIABLE):
        return
    payload = sys.stdin.buffer.read()
    # The daemon's own read-only probe of this harness: its hooks are not a
    # raw event of anybody's session, so they are read and dropped.
    if os.environ.get(_http.PROBE_VARIABLE):
        return
    reply = _daemon_post.post(
        _http.HOOK_PATH % HARNESS,
        payload,
        {
            _http.TERMINAL_WINDOW_HEADER: _http.window_id(os.environ),
            # Our OWN pid, not the CLI's: the daemon walks up from here while this
            # process is still blocked on the response, so the ancestry it reads is
            # provably alive — and this client stays free of a `ps` fork.
            _http.CLIENT_PROCESS_HEADER: str(os.getpid()),
            _http.LAUNCH_MODEL_HEADER: os.environ.get(_http.LAUNCH_MODEL_VARIABLE, ""),
            _http.LAUNCH_EFFORT_HEADER: os.environ.get(_http.LAUNCH_EFFORT_VARIABLE, ""),
        },
    )
    if reply:
        sys.stdout.buffer.write(reply)


if __name__ == "__main__":
    with contextlib.suppress(Exception):
        main()

# Copyright (c) 2026 Zhambyl Yermagambet
"""Provide the server module."""

# The HTTP server for an application that already owns a bound socket and a
# provider graph. api.runtime owns configuration and the port bind. The
# application's lifespan owns all background work.
from __future__ import annotations

import contextlib
import signal
from typing import TYPE_CHECKING

from api import dependencies
from api.app import build_web_application
from api.quiet_server import QuietServer, build_server
from app import injection, provider_audit_storage
from audit.documents import PortAudit

CRASH_EXIT_CODE = 1

if TYPE_CHECKING:
    import socket
    from types import FrameType

    from fastapi import FastAPI


def _bound_port_source(bound_socket: socket.socket) -> tuple[int, str]:
    host, port = bound_socket.getsockname()[:2]
    return int(port), f"http://{host}:{port}"


def _run_uvicorn(quiet_server: QuietServer, bound_socket: socket.socket) -> None:
    try:
        quiet_server.run(sockets=[bound_socket])
    except KeyboardInterrupt:
        return
    finally:
        with contextlib.suppress(OSError):
            bound_socket.close()


def _absorb_signal(_signal_number: int, _frame: FrameType | None) -> None:
    """Let the application runtime complete its shutdown work."""


def run_server(bound_socket: socket.socket, instances: injection.Instances) -> int:
    """Run one configured application on an already-bound socket.

    Returns:
        The exit code: 0 after a clean stop, or 1 after a failed start or stop.

    """
    audit = injection.resolve(instances, provider_audit_storage.recorder)
    port, source = _bound_port_source(bound_socket)
    stream_id = audit.stream_start("", "dashboard", src_path=source)
    try:
        failure = _serve_bound_socket(bound_socket, instances)
    except Exception:
        audit.error("", "dashboard serve", PortAudit(port=port))
        audit.stream_end(stream_id, "crash")
        raise
    if failure is None:
        audit.stream_end(stream_id, "stopped")
        return 0
    audit.error_from(failure, "", "dashboard serve", PortAudit(port=port))
    audit.stream_end(stream_id, "crash")
    return CRASH_EXIT_CODE


def _serve_bound_socket(bound_socket: socket.socket, instances: injection.Instances) -> BaseException | None:
    web_application = build_web_application(instances, run_background_workers=True)
    server = build_server(
        web_application,
        injection.resolve(instances, dependencies.policy).graceful_shutdown_seconds,
    )
    # Uvicorn raises the captured signal again after run(). The absorber lets
    # the application runtime record the completed shutdown first.
    signal.signal(signal.SIGTERM, _absorb_signal)
    try:
        _run_uvicorn(server, bound_socket)
    except SystemExit as exit_request:
        # Uvicorn exits when the start fails. The lifespan failure has the real cause.
        return _lifespan_failure(web_application) or exit_request
    # Uvicorn only logs a failed stop.
    return _lifespan_failure(web_application)


def _lifespan_failure(web_application: FastAPI) -> BaseException | None:
    failure: BaseException | None = web_application.state.lifespan_failure
    return failure

# Copyright (c) 2026 Zhambyl Yermagambet
"""Find the terminal client when a shared Codex server sends a hook."""

from dataclasses import replace
from datetime import datetime
from pathlib import Path

import psutil

from domain.ids import WindowId
from harness.impl.codex.canonical import source_catalog
from harness.impl.codex.canonical.records import CodexHookPayload
from harness.impl.codex.resume import resumed_session
from harness.models.hooks import HarnessHookRequest
from terminal.contract import TerminalMetadata
from terminal.models.values import WindowInfo, WindowProcess

# The first hook can arrive minutes after the client created the session.
# Use the time in the rollout header and allow for client startup.
STARTUP_SECONDS = 30


def _shared_server(process_id: int | None) -> bool:
    if process_id is None:
        return False
    try:
        command = psutil.Process(process_id).cmdline()
    except psutil.Error:
        return False
    return command[1:2] == ["app-server"] and "--managed-daemon" in command


def _started_session(process_id: int, directory: str, timestamp: str) -> bool:
    try:
        started = datetime.fromisoformat(timestamp)
        process = psutil.Process(process_id)
        return (
            started.tzinfo is not None
            and 0 <= started.timestamp() - process.create_time() <= STARTUP_SECONDS
            and process.cwd() == directory
        )
    except (ValueError, OSError, psutil.Error):
        return False


def _client(process: WindowProcess) -> bool:
    command = process.command
    return bool(
        command
        and Path(command[0]).name == "codex"
        and not {"exec", "app-server", "--no-daemon"}.intersection(command),
    )


def _owner(
    windows: tuple[WindowInfo, ...],
    document: CodexHookPayload,
) -> tuple[WindowId | None, int | None]:
    header = source_catalog.session_metadata(document.transcript_path or "")
    if (
        header is None
        or (header.id or header.session_id) != document.session_id
        or source_catalog.parent_thread_id(header)
    ):
        return None, None
    resumed = []
    started = []
    for window in windows:
        for process in window.processes:
            if process.process_id is None or not _client(process):
                continue
            owner = (WindowId(str(window.window_id)), process.process_id)
            if "resume" in process.command:
                if resumed_session(process.command) == document.session_id:
                    resumed.append(owner)
            elif header.cwd and header.timestamp and _started_session(process.process_id, header.cwd, header.timestamp):
                started.append(owner)
    candidates = resumed or started
    return candidates[0] if len(candidates) == 1 else (None, None)


def client_request(
    request: HarnessHookRequest,
    document: CodexHookPayload,
    metadata: TerminalMetadata | None,
) -> HarnessHookRequest:
    """Remove the shared server identity even if no client has a unique match.

    Returns:
        The hook with the terminal and process of its client, if known.

    """
    if not _shared_server(request.harness_process_id):
        return request
    window_id, process_id = None, None
    if metadata is not None and not document.agent_id:
        windows = metadata.last_windows() if document.hook_event_name != "SessionStart" else ()
        window_id, process_id = _owner(windows or metadata.windows(), document)
    return replace(request, terminal_window_id=window_id, harness_process_id=process_id)

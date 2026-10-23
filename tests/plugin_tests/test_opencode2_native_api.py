# Copyright (c) 2026 Zhambyl Yermagambet
"""Call the native server that saved a record, also when it is the background service.

No live scenario starts the background service: its start takes over the
running sessions of the other servers on the computer. These tests replace the
server process and the native client, so they start no process and use no network.
"""

import subprocess  # noqa: S404 -- Build completed native client results; nothing runs.
from pathlib import Path
from types import MappingProxyType, SimpleNamespace
from unittest.mock import Mock
from urllib.parse import urlencode

import psutil
import pytest

from harness.impl.opencode2 import native_api
from harness.impl.opencode2.records import NativeRecord

FIXTURE = Path(__file__).parents[1] / "e2e/fixtures/audit_opencode2_permission.jsonl"
RECORD = NativeRecord.model_validate_json(FIXTURE.read_text()).model_copy(update={"server_process_id": 4242})
EXECUTABLE = "/test-opencode2/bin/opencode2.exe"
PORT = 4096
ENDPOINT = f"http://127.0.0.1:{PORT}"
OTHER_ENDPOINT = "http://127.0.0.1:5096"
SERVICE_COMMAND = (EXECUTABLE, "serve", "--service")
PRIVATE_COMMAND = (EXECUTABLE, "serve", "--stdio", "--port", "0")
STATUS_COMMAND = (EXECUTABLE, "service", "status")
ENVIRONMENT = MappingProxyType({"OPENCODE_CONFIG_DIR": "/test-opencode2-config"})
METHOD = "POST"
PATH = "/api/permission/per_test/reply"
BODY = '{"reply":"once"}'
QUERY = urlencode((("location[directory]", RECORD.session.location.directory),))
# The part of the native client command that names the request.
REQUEST = (METHOD, f"{PATH}?{QUERY}", "--data", BODY)
ANSWER = b'{"ok":true}'


def _native_client(
    monkeypatch: pytest.MonkeyPatch,
    command: tuple[str, ...],
    start_offset: float = -1,
    profile: str = ENDPOINT,
) -> Mock:
    """Replace the server process of the record and the native client.

    ``start_offset`` is the start of the server, in seconds after the event.

    Returns:
        The replaced native client. It records each command.

    """
    assert RECORD.event.created is not None
    server = Mock(spec=psutil.Process)
    server.cmdline.return_value = list(command)
    server.create_time.return_value = RECORD.event.created / 1000 + start_offset
    server.exe.return_value = EXECUTABLE
    server.environ.return_value = dict(ENVIRONMENT)
    server.net_connections.return_value = [SimpleNamespace(
        status=psutil.CONN_LISTEN, laddr=SimpleNamespace(ip="127.0.0.1", port=PORT),
    )]
    monkeypatch.setattr("harness.impl.opencode2.native_api.psutil.Process", Mock(return_value=server))
    outputs = {STATUS_COMMAND: f"{profile}\n".encode()}
    client = Mock(side_effect=lambda arguments, **_options: subprocess.CompletedProcess(
        arguments, 0, stdout=outputs.get(arguments, ANSWER),
    ))
    monkeypatch.setattr("harness.impl.opencode2.native_api.subprocess.run", client)
    return client


def test_service_uses_its_matching_profile(monkeypatch: pytest.MonkeyPatch) -> None:
    """Use the native service profile when it names the server of the record."""
    client = _native_client(monkeypatch, SERVICE_COMMAND)

    assert native_api.request(RECORD, METHOD, PATH, BODY) == ANSWER
    commands = [call.args[0] for call in client.call_args_list]
    assert commands == [STATUS_COMMAND, (EXECUTABLE, "api", *REQUEST)]
    assert all(call.kwargs["env"] == ENVIRONMENT for call in client.call_args_list)


def test_profile_of_another_server_is_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    """Send nothing when the service profile names another server."""
    client = _native_client(monkeypatch, SERVICE_COMMAND, profile=OTHER_ENDPOINT)

    with pytest.raises(ValueError, match="The native service profile names another server"):
        native_api.request(RECORD, METHOD, PATH, BODY)
    client.assert_called_once()
    assert client.call_args.args[0] == STATUS_COMMAND


def test_private_server_uses_its_endpoint(monkeypatch: pytest.MonkeyPatch) -> None:
    """Name the endpoint of a private server, which has no service profile."""
    client = _native_client(monkeypatch, PRIVATE_COMMAND)

    assert native_api.request(RECORD, METHOD, PATH, BODY) == ANSWER
    client.assert_called_once()
    assert client.call_args.args[0] == (EXECUTABLE, "api", "--server", ENDPOINT, *REQUEST)


@pytest.mark.parametrize(("command", "start_offset"), [
    # The process started after the event, so it is another server.
    (SERVICE_COMMAND, 1.0),
    # The process ID now belongs to a program that is not a native server.
    ((EXECUTABLE, "run", "--standalone"), -1.0),
])
def test_changed_server_identity_is_refused(
    monkeypatch: pytest.MonkeyPatch,
    command: tuple[str, ...],
    start_offset: float,
) -> None:
    """Send nothing when the process of the record is not the same server."""
    client = _native_client(monkeypatch, command, start_offset)

    with pytest.raises(ValueError, match="The native server identity changed"):
        native_api.request(RECORD, METHOD, PATH, BODY)
    client.assert_not_called()

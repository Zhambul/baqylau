# Copyright (c) 2026 Zhambyl Yermagambet
"""The daemon start does not load the libraries that only a later request or event uses."""

import json
import subprocess  # noqa: S404 -- Run a fixed start script in a fresh Python process.
import sys
from pathlib import Path

import httpx
import pytest
import yaml
from fastapi.testclient import TestClient

from api.app import build_web_application
from dashboard import dictation_credentials
from notify.channels import webpush_availability

START_TIMEOUT_SECONDS = 60
# Each library loads on its first use: YAML for /openapi.yaml, the HTTP client
# for a Telegram call or a dictation grant, keyring for an extension secret,
# the crypto backend for Web Push, and bashlex for the first shell scan.
LOADED_ON_USE = ("yaml", "httpx", "keyring", "cryptography", "bashlex")
START_SCRIPT = """
import http.client, json, os, signal, sys, threading
from pathlib import Path
from api.runtime import ApplicationConfig, DashboardApplication

found = {}


def endpoint_ready(endpoint):
    def read_health():
        connection = http.client.HTTPConnection(endpoint.host, endpoint.port, timeout=30)
        connection.request("GET", "/api/health")
        found["status"] = connection.getresponse().status
        found["loaded"] = sorted(name for name in json.loads(sys.argv[2]) if name in sys.modules)
        os.kill(os.getpid(), signal.SIGTERM)

    threading.Thread(target=read_health, daemon=True).start()


config = ApplicationConfig(
    data_directory=Path(sys.argv[1]), port=0, terminal="pty", notify_telegram=False, notify_webpush=False,
)
report = DashboardApplication(config).run(endpoint_ready)
print(json.dumps({"exit_code": report.exit_code, **found}))
"""
GRANT_TOKEN = "grant-token"  # noqa: S105 -- A test value, not a credential.
GRANT_SECONDS = 30
DICTATION_KEY = "dictation-key"


class _GrantServer:
    """Answer each grant request, and keep the requests."""

    def __init__(self) -> None:
        """Start with no requests."""
        self.requests: list[httpx.Request] = []

    def post(
        self,
        url: str,
        *,
        content: bytes,
        headers: dict[str, str],
        timeout: float,
    ) -> httpx.Response:
        """Keep one request and answer it with a grant.

        Returns:
            The grant response.

        """
        assert timeout == dictation_credentials.GRANT_TIMEOUT_SECONDS
        request = httpx.Request("POST", url, content=content, headers=headers)
        self.requests.append(request)
        body = {"access_token": GRANT_TOKEN, "expires_in": GRANT_SECONDS}
        return httpx.Response(httpx.codes.OK, json=body, request=request)


def test_start_loads_no_library_of_a_later_use(tmp_path: Path) -> None:
    """A started daemon answers its health request with none of these libraries loaded."""
    result = subprocess.run(  # noqa: S603 -- The current interpreter runs fixed test code, without a shell.
        (sys.executable, "-c", START_SCRIPT, str(tmp_path), json.dumps(LOADED_ON_USE)),
        capture_output=True, text=True, check=False, timeout=START_TIMEOUT_SECONDS,
    )
    assert result.returncode == 0, result.stderr
    outcome = json.loads(result.stdout.splitlines()[-1])
    assert outcome == {"exit_code": 0, "status": 200, "loaded": []}, result.stderr


def test_yaml_document_has_the_json_document() -> None:
    """The YAML route loads its library on the first request and serves the same document."""
    client = TestClient(build_web_application())
    yaml_reply = client.get("/openapi.yaml")

    assert yaml_reply.status_code == httpx.codes.OK
    assert yaml_reply.headers["content-type"].startswith("application/yaml")
    assert yaml.safe_load(yaml_reply.text) == client.get("/openapi.json").json()


def test_dictation_grant_sends_the_installed_key(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """A grant loads the HTTP client on its first call and sends the installed key."""
    key_file = tmp_path / "api-key"
    key_file.write_text(f"{DICTATION_KEY}\n", encoding="utf-8")
    monkeypatch.setenv("BAQYLAU_DICTATION_KEY_FILE", str(key_file))
    monkeypatch.delenv("BAQYLAU_DICTATION_GRANT_URL", raising=False)
    server = _GrantServer()
    monkeypatch.setattr(httpx, "post", server.post)

    granted = dictation_credentials.grant(GRANT_SECONDS)

    assert granted == dictation_credentials.GrantResponse(access_token=GRANT_TOKEN, expires_in=GRANT_SECONDS)
    assert [str(request.url) for request in server.requests] == [dictation_credentials.DEEPGRAM_GRANT_URL]
    assert server.requests[0].headers["Authorization"] == f"Token {DICTATION_KEY}"
    assert json.loads(server.requests[0].content) == {"ttl_seconds": GRANT_SECONDS}


def test_web_push_is_on_with_the_crypto_backend() -> None:
    """The first availability check loads the installed crypto backend and reports Web Push on."""
    assert webpush_availability.enabled()
    assert "notify.channels.webpush_crypto" in sys.modules

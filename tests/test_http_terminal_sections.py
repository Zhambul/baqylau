# Copyright (c) 2026 Zhambyl Yermagambet
"""The section read of a pane answers over HTTP with its own headers and the security headers."""

from __future__ import annotations

from http import HTTPStatus
from typing import TYPE_CHECKING

from api.config import SECURITY_HEADERS
from tests import http_test_assets, http_test_controls, http_test_server_runtime

if TYPE_CHECKING:
    from tests.http_test_requests import HttpHeadersResponse

KNOWN_PATH = "/api/extension-terminal/sessions/session-one/mirror?columns=60&rows=24"
UNKNOWN_PATH = "/api/extension-terminal/sessions/session-two/scoreboard?columns=60&rows=24"


def _assert_no_sections(reply: HttpHeadersResponse) -> None:
    assert reply.status == HTTPStatus.OK
    assert reply.body.json == {"views": [], "unavailable": []}
    assert reply.headers["Cache-Control"] == "no-store"
    for name, header_value in SECURITY_HEADERS.items():
        assert reply.headers[name] == header_value


def test_a_pane_reads_its_sections_uncached() -> None:
    """A known session and an unknown session both answer, and a pane never caches the reply."""
    with http_test_assets.running_server(http_test_server_runtime.application()) as server:
        replies = (
            http_test_controls.get_response(server, KNOWN_PATH),
            http_test_controls.get_response(server, UNKNOWN_PATH),
            http_test_controls.get_response(server, KNOWN_PATH),
        )

    for reply in replies:
        _assert_no_sections(reply)


def test_a_pane_size_out_of_range_is_refused() -> None:
    """The size and the kind of the pane are checked before the section read."""
    with http_test_assets.running_server(http_test_server_runtime.application()) as server:
        too_small = http_test_controls.get_response(server, KNOWN_PATH.replace("columns=60", "columns=0"))
        unknown_pane = http_test_controls.get_response(server, KNOWN_PATH.replace("/mirror?", "/sidebar?"))

    assert too_small.status == HTTPStatus.BAD_REQUEST
    assert unknown_pane.status == HTTPStatus.BAD_REQUEST

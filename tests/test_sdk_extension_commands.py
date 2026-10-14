# Copyright (c) 2026 Zhambyl Yermagambet
"""Submit durable extension commands through the typed SDK resource."""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest
from baqylau_extension_api.models.base import MAX_IDENTIFIER_LENGTH
from baqylau_extension_api.models.scopes import InstallationScope
from pydantic import ValidationError

from api.extensions.command_models import ExtensionCommandRequest
from tests.sdk_test_resources import extensions_resource
from tests.sdk_test_support import _transport_response

if TYPE_CHECKING:
    from pydantic import BaseModel, TypeAdapter

OWNER = "test.owner"
COMMAND_ID = "test.owner.command"
SCOPE = InstallationScope()
REQUEST_KEY = "request-1"
ARGUMENTS = '"input"'
JOB_ID = "job-1"
FIRST_REVISION = 1

type TransportPost = tuple[str, BaseModel, set[int], float | None]


class CommandTransport:
    """Answer one typed command request."""

    def __init__(self) -> None:
        """Create an empty request record."""
        self.posts: list[TransportPost] = []

    def post[Response](
        self,
        path: str,
        document: BaseModel,
        adapter: TypeAdapter[Response],
        accepted_statuses: set[int],
        *,
        timeout: float | None = None,
    ) -> tuple[int, Response]:
        """Record the request and answer one finished job.

        Returns:
            HTTP 200 and the typed job response.

        """
        self.posts.append((path, document, accepted_statuses, timeout))
        return 202, _transport_response(adapter, {
            "job_id": JOB_ID, "kind": "command", "state": "accepted", "revision": FIRST_REVISION,
        })


def test_extension_command_posts_the_request() -> None:
    """The SDK posts the exact request key and arguments."""
    transport = CommandTransport()
    request = ExtensionCommandRequest(
        scope=SCOPE.model_dump_json(), request_key=REQUEST_KEY, arguments=ARGUMENTS,
    )
    job = extensions_resource(transport).commands.submit(OWNER, COMMAND_ID, request)

    posted = transport.posts[0]
    assert posted[0] == f"/api/extensions/{OWNER}/commands/{COMMAND_ID}"
    assert isinstance(posted[1], ExtensionCommandRequest)
    assert posted[1].request_key == REQUEST_KEY
    assert (job.job_id, job.state, job.revision) == (JOB_ID, "accepted", FIRST_REVISION)


@pytest.mark.parametrize("request_key", ["bad key", "-x", "x" * (MAX_IDENTIFIER_LENGTH + 1)])
def test_command_refuses_a_bad_request_key(request_key: str) -> None:
    """The route validates the key as the job binding does, so a bad key is a 400, not an internal error."""
    with pytest.raises(ValidationError):
        ExtensionCommandRequest(scope=SCOPE.model_dump_json(), request_key=request_key, arguments=ARGUMENTS)


@pytest.mark.parametrize(
    "change",
    [{"expected_state_revision": "state 1"}, {"expected_state_revision": "-state"}, {"arguments": ""}],
    ids=["revision with a space", "revision that starts with -", "empty arguments"],
)
def test_command_refuses_bad_fields(change: dict[str, str]) -> None:
    """The route validates the fields as the command request does, so a bad field is a 400, not an internal error."""
    fields = {"scope": SCOPE.model_dump_json(), "request_key": REQUEST_KEY, "arguments": ARGUMENTS}
    with pytest.raises(ValidationError):
        ExtensionCommandRequest.model_validate({**fields, **change})

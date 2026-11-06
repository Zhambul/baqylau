# Copyright (c) 2026 Zhambyl Yermagambet
"""Ask the dashboard to start the session of an automation."""

from __future__ import annotations

from http import client as http_client
from pathlib import Path
from typing import TYPE_CHECKING, Annotated

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from core.daemon import contract as daemon_contract
from domain.ids import HarnessName, WindowId

if TYPE_CHECKING:
    from dashboard.automation_models import Automation

LAUNCH_TIMEOUT_SECONDS = 60
LAUNCH_PATH = "/api/sessions"
STARTED_STATUS = "started"
REFUSED_STATUS = "refused"


class LaunchBody(BaseModel):
    """The launch request of the dashboard (`POST /api/sessions`)."""

    model_config = ConfigDict(frozen=True)

    harness: HarnessName
    working_directory: str
    initial_text: str
    # The request names this field `model_id`.
    model: Annotated[str | None, Field(serialization_alias="model_id")] = None
    effort: str | None = None


class LaunchAnswer(BaseModel):
    """The launch answer of the dashboard."""

    model_config = ConfigDict(extra="ignore", frozen=True)

    status: str
    window_id: WindowId | None = None
    reason: str | None = None

    @property
    def started(self) -> bool:
        """Whether the dashboard opened a window for the session.

        Returns:
            True when the dashboard accepted the launch.

        """
        return self.status == STARTED_STATUS


def launch(automation: Automation, prompt: str) -> LaunchAnswer:
    """Ask the dashboard to start the session of an automation.

    Returns:
        The answer of the dashboard. A dashboard that does not answer refuses.

    """
    body = LaunchBody(
        harness=automation.harness,
        working_directory=str(Path(automation.directory).expanduser()),
        initial_text=prompt,
        model=automation.model,
        effort=automation.effort,
    )
    connection = http_client.HTTPConnection(
        daemon_contract.HOST_ADDRESS, daemon_contract.PORT_NUMBER, timeout=LAUNCH_TIMEOUT_SECONDS,
    )
    try:
        answer = _post(connection, body)
    except (OSError, http_client.HTTPException) as error:
        return LaunchAnswer(status=REFUSED_STATUS, reason=f"the dashboard did not answer: {error}")
    finally:
        connection.close()
    return answer


def _post(connection: http_client.HTTPConnection, launch_body: LaunchBody) -> LaunchAnswer:
    payload = launch_body.model_dump_json(by_alias=True).encode()
    connection.putrequest("POST", LAUNCH_PATH)
    connection.putheader("Content-Type", "application/json")
    connection.putheader("Content-Length", str(len(payload)))
    connection.endheaders(payload)
    response = connection.getresponse()
    try:
        return LaunchAnswer.model_validate_json(response.read())
    except ValidationError:
        return LaunchAnswer(status=REFUSED_STATUS, reason=f"the dashboard answered {response.status}")

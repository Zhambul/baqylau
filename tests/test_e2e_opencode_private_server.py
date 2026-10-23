# Copyright (c) 2026 Zhambyl Yermagambet
"""Keep each OpenCode2 terminal of the E2E kit on its own private server.

A native CLI without `--standalone` uses the background service and starts it
when it does not run. All OpenCode2 servers on this computer use one native
store. At its start, a service resumes each session that has a claim in that
store, also a session that a live private server runs: it stops the tool of that
session and runs the next step itself. In the failed restart journeys of run
pytest-3185, each "The server restarted while you were working" message came
0.2 to 0.4 seconds after another test started `serve --service`.
"""

import pytest

from sdk.client import SessionRef
from tests.e2e.testkit import journey_launch
from tests.e2e.testkit.references import SessionSpec
from tests.harness_names import OPENCODE_HARNESS

SPEC = SessionSpec(OPENCODE_HARNESS, "opencode-go/deepseek-v4.1-flash", "low")
WORKSPACE = "/test-workspace"
RESUMED = SessionRef("ses_e95bb12faffe3p563X6tWbmhpX")


@pytest.mark.parametrize("resume", [None, RESUMED])
@pytest.mark.parametrize("prompt", ["Reply only with READY.", ""])
def test_terminal_journey_starts_no_service(resume: SessionRef | None, prompt: str) -> None:
    """Start each terminal journey with a private server, as a dashboard launch does."""
    arguments = journey_launch.launch_arguments(OPENCODE_HARNESS, SPEC, resume, WORKSPACE, prompt)

    assert "--standalone" in arguments

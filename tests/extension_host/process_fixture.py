# Copyright (c) 2026 Zhambyl Yermagambet
"""Start the actual dashboard application with private data and package roots."""

import os
from collections.abc import Iterator
from contextlib import ExitStack, contextmanager
from pathlib import Path

from api.runtime import ApplicationConfig
from harness.services.usage_state import USAGE_INITIAL_DELAY_VARIABLE
from sdk.client import BaqylauClient
from tests.e2e.testkit.process import ApplicationProcess

# An open page reads the plan limits, and each read starts the installed harness
# programs. These tests do not check the limits, so the first read comes after the test.
USAGE_DELAY_SECONDS = "3600"


def application_config(directory: Path, *, read_only: bool = False) -> ApplicationConfig:
    """Build the private application configuration for one test directory.

    Returns:
        A configuration whose data, packages, and terminal are private.

    """
    return ApplicationConfig(
        data_directory=directory, extension_roots=(directory / "packages",), port=0,
        terminal="pty", notify_telegram=False, notify_webpush=False,
        extension_read_only=read_only,
        base_environment={**os.environ, USAGE_INITIAL_DELAY_VARIABLE: USAGE_DELAY_SECONDS},
    )


@contextmanager
def running_application(directory: Path) -> Iterator[tuple[BaqylauClient, ApplicationProcess]]:
    """Yield a ready client and its process without requiring a clean stop.

    Yields:
        The ready client and the process which serves it.

    """
    process = ApplicationProcess.start(application_config(directory))
    with ExitStack() as cleanup:
        cleanup.callback(process.stop)
        client = BaqylauClient(process.endpoint.url)
        cleanup.callback(client.close)
        client.application.wait_until_ready()
        yield client, process


@contextmanager
def running_catalog(directory: Path, *, read_only: bool = False) -> Iterator[BaqylauClient]:
    """Use the product process path and the public typed HTTP client.

    Yields:
        A ready client whose process and data are private to this test.

    """
    config = application_config(directory, read_only=read_only)
    process = ApplicationProcess.start(config)
    with ExitStack() as cleanup:
        cleanup.callback(process.stop)
        client = BaqylauClient(process.endpoint.url)
        cleanup.callback(client.close)
        client.application.wait_until_ready()
        yield client
    assert process.stop() == 0

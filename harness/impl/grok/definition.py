# Copyright (c) 2026 Zhambyl Yermagambet
"""Declare the Grok Build runtime."""

import os
from pathlib import Path

from domain.ids import HarnessName
from harness.executable import installed_executable
from harness.models.definition import HarnessDefinition
from harness.models.runtime import HarnessRuntimeConfig

HARNESS = HarnessName("grok")


def default_runtime_config() -> HarnessRuntimeConfig:
    """Locate the CLI and its configuration.

    Returns:
        The local Grok installation.

    """
    return HarnessRuntimeConfig(
        installed_executable((str(Path.home() / ".local/bin/grok"),), "grok"),
        Path(os.environ.get("GROK_HOME") or Path.home() / ".grok"),
    )


DEFINITION = HarnessDefinition(HARNESS, default_runtime_config)

# Copyright (c) 2026 Zhambyl Yermagambet
"""Answer a worker prompt with a NUL as unavailable, and keep no PTY descriptor open.

The prompt was a command-line argument, which cannot hold a NUL. The start of
the provider raised ValueError, the PTY closed its descriptors only for
OSError, and the worker got a transport error, not "unavailable".
"""

from __future__ import annotations

import gc
from contextlib import closing
from pathlib import Path
from typing import TYPE_CHECKING, cast

from baqylau_extension_api.models.inference import InferenceRequest

from extensions.inference_access import HostInferenceService
from inference import default as inference_default, options as inference_options
from terminal.impl.pty.plugin import pty_plugin
from tests.inference_support import Audit, Usage

if TYPE_CHECKING:
    from audit.recorder import AuditRecorder

DESCRIPTORS = Path("/dev/fd")


def test_nul_prompt_keeps_no_descriptor() -> None:
    """The provider `true` gives no answer, so the call is unavailable; no PTY descriptor stays open."""
    terminal = pty_plugin()
    models = inference_default.DefaultModelFactory(
        terminal, Usage(), cast("AuditRecorder", Audit()),
        inference_options.DefaultModelOptions(timeout_seconds=5, executable_resolver=lambda _name: "/usr/bin/true"),
    )
    service = HostInferenceService(models, "baqylau.git")
    # Earlier tests in the same process can leave objects that close their
    # descriptors only when they are collected. Collect them before the count.
    gc.collect()
    before = len(tuple(DESCRIPTORS.iterdir()))

    with closing(terminal):
        outcome = service.infer(InferenceRequest(prompt="Write a commit message.\n+binary\x00tail\n"))

    assert outcome.status == "unavailable"
    assert len(tuple(DESCRIPTORS.iterdir())) == before

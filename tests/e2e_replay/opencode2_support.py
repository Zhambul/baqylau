# Copyright (c) 2026 Zhambyl Yermagambet
"""Use the normal application graph with a test terminal."""

from dataclasses import replace
from pathlib import Path

from app import injection, provider_runtime
from engine.interpret.loop import Interpreter
from harness.hooks.recorder import OrderedHookRecorder
from harness.impl.opencode2.definition import default_runtime_config
from harness.impl.opencode2.sources import HARNESS
from harness.runtime import HarnessRuntimeConfig, default_harness_runtime_configs
from terminal.models import values
from tests import fake_terminal
from tests.provider_graph import ProviderGraph

WINDOW = "opencode-test-window"


def application(directory: Path, cli_process_id: int | None = None) -> ProviderGraph:
    """Build an isolated graph with an OpenCode2 log directory.

    When a test gives the process of the OpenCode2 TUI, the test window hosts
    it, so that the panes of its sessions open there.

    Returns:
        The application graph.

    """
    window = fake_terminal.window(WINDOW)
    if cli_process_id is not None:
        window = replace(window, processes=(values.WindowProcess(cli_process_id, ("opencode",)),))
    graph = ProviderGraph()
    injection.seed(
        graph.instances, provider_runtime.terminal_plugin, fake_terminal.FakeTerminal(windows=(window,)).plugin(),
    )
    injection.seed(
        graph.instances, provider_runtime.harness_runtime_configs,
        default_harness_runtime_configs().updated(
            HARNESS, HarnessRuntimeConfig(default_runtime_config().executable, directory),
        ),
    )
    return graph


def drain(provider_graph: ProviderGraph) -> None:
    """Process registration, then read the newly registered source.

    A hook gets its reply before its raw events are written, so the drain
    waits for the hook writes first.
    """
    provider_graph.provider("hook_recorder", OrderedHookRecorder).flush()
    interpreter = provider_graph.provider("interpreter", Interpreter)
    interpreter.tick()
    provider_graph.reaction_loop.tick()
    interpreter.tick()
    provider_graph.reaction_loop.tick()

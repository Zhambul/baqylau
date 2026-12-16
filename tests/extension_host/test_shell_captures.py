# Copyright (c) 2026 Zhambyl Yermagambet
"""The hook gets the programs that enabled packages capture, merged by program, and none from a closing registry."""

from dataclasses import replace

from baqylau_extension_api.manifest.captures import ShellCapture

from extensions.registry import ActiveExtensionRegistry
from extensions.registry_package import RegistryPackage
from extensions.shell_captures import ActiveShellCapture, active_shell_captures, registry_captures
from tests.extension_api import service_samples
from tests.extension_host import registry_fixture


def capturing(owner: str, skipped: tuple[str, ...]) -> RegistryPackage:
    """Give an enabled package that captures `adapters` and skips some first words.

    Returns:
        The package.

    """
    package = registry_fixture.peer(owner)
    captures = (ShellCapture(program="adapters", skipped=skipped),)
    contributions = package.manifest.contributions.model_copy(update={"shell_captures": captures})
    return replace(package, manifest=package.manifest.model_copy(update={"contributions": contributions}))


def test_skipped_words_of_all_packages_merge() -> None:
    """Two packages that capture one program give one capture, with the skipped words of both."""
    snapshot = registry_fixture.snapshot(
        capturing(service_samples.ALPHA, ("vault",)), capturing(service_samples.BETA, ("env",)),
    )

    assert active_shell_captures(snapshot) == (ActiveShellCapture("adapters", frozenset(("vault", "env"))),)


def test_a_closing_registry_gives_no_capture() -> None:
    """The hook is still recorded while the registry closes for shutdown, with no copies."""
    registry = ActiveExtensionRegistry("empty")
    registry.close_registry(timeout_seconds=1)

    assert registry_captures(registry) == ()

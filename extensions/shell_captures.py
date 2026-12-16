# Copyright (c) 2026 Zhambyl Yermagambet
"""List the programs whose calls the enabled packages of one published runtime capture."""

from dataclasses import dataclass

from extensions.registry_contract import ExtensionRegistry, RegistryClosedError
from extensions.registry_snapshot import RuntimeSnapshot


@dataclass(frozen=True)
class ActiveShellCapture:
    """One captured program, and the first arguments whose calls keep no copy."""

    program: str
    skipped: frozenset[str]


def registry_captures(registry: ExtensionRegistry) -> tuple[ActiveShellCapture, ...]:
    """Read the captures of the published runtime; they are optional, so a registry that closes gives none.

    Returns:
        The captures.

    """
    try:
        with registry.read_snapshot() as read:
            return active_shell_captures(read.snapshot)
    except RegistryClosedError:
        return ()


def active_shell_captures(snapshot: RuntimeSnapshot) -> tuple[ActiveShellCapture, ...]:
    """Merge the captures of the enabled packages by program; a word that one package skips is skipped for all.

    Returns:
        The captures, in program order.

    """
    captures = tuple(
        capture for package in snapshot.packages if package.entry.state == "enabled"
        for capture in package.manifest.contributions.shell_captures
    )
    programs = sorted({capture.program for capture in captures})
    return tuple(
        ActiveShellCapture(program, frozenset(
            word for capture in captures if capture.program == program for word in capture.skipped
        ))
        for program in programs
    )

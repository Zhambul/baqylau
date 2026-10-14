# Copyright (c) 2026 Zhambyl Yermagambet
"""Find the active package that declares a command capability, and bind stored calls to its runtime."""

from baqylau_extension_api.contracts.operations import ExtensionCommands
from baqylau_extension_api.errors import ExtensionContractError
from baqylau_extension_api.models.commands import CommandBinding, CommandRequest
from baqylau_extension_api.operations import commands as command_operations
from baqylau_extension_api.schemas import SchemaSet

from extensions.registry_package import RegistryPackage


class CommandNotFoundError(LookupError):
    """Reject a command whose package or declaration is not active."""


def command_package(
    packages: tuple[RegistryPackage, ...], extension_id: str,
) -> tuple[RegistryPackage, ExtensionCommands]:
    """Find the active package of one extension and its command capability.

    Returns:
        The package and its command capability.

    Raises:
        CommandNotFoundError: If no active package declares commands for the extension.

    """
    for package in packages:
        if package.manifest.extension_id != extension_id:
            continue
        plugin = package.plugin
        if plugin is not None and plugin.capabilities.commands is not None:
            return package, plugin.capabilities.commands
    message = "extension command not found"
    raise CommandNotFoundError(message)


def runtime_revision(package: RegistryPackage) -> str:
    """Read the runtime revision that the package runs in.

    Returns:
        The revision, or an empty text for a package without a runtime.

    """
    return "" if package.environment is None else package.environment.runtime_revision


def current_binding(package: RegistryPackage, binding: CommandBinding) -> CommandBinding:
    """Bind a stored call to the runtime that the package runs in now.

    The runtime revision names one worker generation, and each restart or
    lifecycle change starts a new one. The package and its settings tell if a
    stored job is still valid, so its binding follows the runtime.

    Returns:
        The binding with the current runtime revision.

    """
    return CommandBinding(
        extension_id=binding.extension_id,
        operation_id=binding.operation_id,
        scope=binding.scope,
        runtime_revision=runtime_revision(package),
        call_id=binding.call_id,
        job_id=binding.job_id,
        request_key=binding.request_key,
    )


def current_request(package: RegistryPackage, request: CommandRequest) -> CommandRequest:
    """Bind a stored request to the runtime that the package runs in now.

    Returns:
        The request with the current runtime revision.

    """
    return CommandRequest(
        binding=current_binding(package, request.binding),
        arguments=request.arguments,
        settings_revision=request.settings_revision,
        settings=request.settings,
        expected_state_revision=request.expected_state_revision,
    )


def runnable_request(package: RegistryPackage, request: CommandRequest) -> CommandRequest | None:
    """Bind a stored request to the current runtime when the package and its settings still accept it.

    A restart or a change of another extension starts a new runtime, and the
    job stays valid. A settings change makes it stale. A package update that
    removes the command or changes its arguments also makes it stale, so the
    current package checks the request again.

    Returns:
        The request for the current runtime, or None when it is stale.

    """
    if request.settings_revision != package.settings.revision:
        return None
    try:
        return command_operations.validate_command_request(
            package.manifest, SchemaSet(package.manifest.schemas), current_request(package, request),
        )
    except ExtensionContractError:
        return None

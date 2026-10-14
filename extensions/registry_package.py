# Copyright (c) 2026 Zhambyl Yermagambet
"""Bind validated metadata to an optional prepared capability set."""

from collections.abc import Iterable
from dataclasses import dataclass, field

from baqylau_extension_api.contracts.plugin import ExtensionPlugin
from baqylau_extension_api.manifest.package import ExtensionManifest
from baqylau_extension_api.models.directory import DirectoryEntry
from baqylau_extension_api.models.environment import ExtensionEnvironment
from baqylau_extension_api.models.scopes import ExtensionScope
from baqylau_extension_api.runtime.service_provider import ServiceProvider
from baqylau_extension_api.schemas import SchemaSet

from extensions.models.registry import RuntimeSettings
from extensions.models.scope_relations import ResolvedSettings, ScopeRelations


@dataclass(frozen=True)
class RegistryPackage:
    """Keep worker ownership with the manager; the registry only borrows capabilities."""

    manifest: ExtensionManifest
    entry: DirectoryEntry
    environment: ExtensionEnvironment | None = None
    plugin: ExtensionPlugin | None = None
    settings: RuntimeSettings = field(default_factory=RuntimeSettings)
    relations: ScopeRelations | None = None

    @property
    def resolved_settings(self) -> ResolvedSettings:
        """The settings, resolving a session's related scopes through the snapshot's relation reader."""
        return ResolvedSettings(self.settings, self.relations)

    def service_provider(self, schemas: SchemaSet, scope: ExtensionScope) -> ServiceProvider:
        """Select immutable peer data for use while a registry read is held.

        Returns:
            Metadata for an installed package and capabilities only when enabled.

        """
        return ServiceProvider(
            manifest=self.manifest, schemas=schemas, environment=self.environment,
            queries=None if self.plugin is None else self.plugin.capabilities.queries,
            settings_revision=self.settings.revision, settings=self.resolved_settings.for_scope(scope),
        )


def active_owners(registry_packages: Iterable[RegistryPackage]) -> frozenset[str]:
    """Name the extensions whose package has a running plugin.

    A job of another extension waits, because its package can become active again.

    Returns:
        The extension ids of the active packages.

    """
    return frozenset(package.manifest.extension_id for package in registry_packages if package.plugin is not None)


def enabled_packages(registry_packages: tuple[RegistryPackage, ...]) -> tuple[RegistryPackage, ...]:
    """Select the enabled packages.

    A published snapshot also holds the installed packages that are disabled.
    They have no plugin, so they have no presenter and run no capability.

    Returns:
        The enabled packages, in package order.

    """
    return tuple(package for package in registry_packages if package.entry.state == "enabled")

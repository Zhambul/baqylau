# Copyright (c) 2026 Zhambyl Yermagambet
"""Name the stores and the run context of one observer job."""

import time
from collections.abc import Callable
from dataclasses import dataclass

from extensions.control_policy import ExtensionControlPolicy
from extensions.observer_packages import ObserverPackage
from extensions.pass_health import PassHealth
from extensions.registry_package import RegistryPackage
from repository.contract.extension_jobs import ExtensionJobRepository
from repository.contract.extension_observers import ExtensionObserverRepository


@dataclass(frozen=True)
class ResultOwner:
    """Name the package runtime and the committing manager of one job result."""

    extension_id: str
    runtime_revision: str
    manager_id: str | None


@dataclass(frozen=True)
class ObserverRun:
    """Bind one observer package to the manager that committed its runtime."""

    package: ObserverPackage
    manager_id: str

    @property
    def owner(self) -> ResultOwner:
        """The package runtime and the manager that the job result belongs to."""
        return ResultOwner(self.package.extension_id, self.package.runtime_revision, self.manager_id)


@dataclass(frozen=True)
class ObserverJobContext:
    """Keep the borrowed packages, the checked manager, the write policy, and the health report for one run."""

    packages: tuple[RegistryPackage, ...]
    manager_id: str
    policy: ExtensionControlPolicy
    health: PassHealth


@dataclass(frozen=True)
class ObserverStores:
    """Keep the job store, the observer store, and the settlement clock together."""

    observers: ExtensionObserverRepository
    jobs: ExtensionJobRepository
    clock: Callable[[], float] = time.time


@dataclass(frozen=True)
class JobHost:
    """Keep what the job executor gives a command run: the result stores, the committing manager, and health.

    A command can run with no committed manager. Then a result with new
    observations is rejected, because only that manager can store them.
    """

    stores: ObserverStores
    manager_id: str | None
    health: PassHealth

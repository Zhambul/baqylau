# Copyright (c) 2026 Zhambyl Yermagambet
"""Name the services that the daemon gives its job executor."""

from dataclasses import dataclass, field

from baqylau_extension_api.runtime.call_grants import HostCallLedger

from audit.failures import CoalescingFailureRecorder
from extensions.control_policy import ExtensionControlPolicy
from extensions.models.workers import WorkerPolicy
from extensions.observer_models import ObserverStores
from extensions.pass_health import PassHealth
from extensions.registry_contract import ExtensionRegistry
from extensions.runtime_identity import ManagerStateReads
from extensions.source_scope_contract import ExtensionScopeRegistry


@dataclass(frozen=True)
class JobExecutorServices:
    """Keep the registry, the job stores, the manager, the failure and health reports, and the call limits.

    Each job runs under a host call grant from the ledger, so the job can
    call the services of other extensions.
    """

    registry: ExtensionRegistry
    stores: ObserverStores
    manager: ManagerStateReads
    failures: CoalescingFailureRecorder
    health: PassHealth
    ledger: HostCallLedger
    limits: WorkerPolicy
    policy: ExtensionControlPolicy = field(default_factory=ExtensionControlPolicy)
    scopes: ExtensionScopeRegistry | None = None

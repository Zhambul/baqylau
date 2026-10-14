# Copyright (c) 2026 Zhambyl Yermagambet
"""Disable an extension that failed too many consecutive worker calls."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING
from uuid import uuid4

from audit.failures import CoalescingFailureRecorder, FailureContext
from extensions.lifecycle_control_contract import ExtensionLifecycleControl

if TYPE_CHECKING:
    from extensions.models.extension_health import ExtensionHealth

REFUSED_DISABLE = "extension failure disable refused"
ACCEPTED = frozenset(("accepted", "replayed"))


@dataclass(frozen=True)
class FailureDisable:
    """Submit one recorded failure operation; a refused change goes to the audit and never stops the engine."""

    control: ExtensionLifecycleControl
    failures: CoalescingFailureRecorder

    def __call__(self, health: ExtensionHealth) -> None:
        """Disable the failed extension and its required dependents.

        The manager refuses a change while another change waits. The next
        failure asks again.
        """
        try:
            admission = self.control.disable_failed(health.extension_id, f"failure-{uuid4().hex}")
        except Exception:  # noqa: BLE001 -- A refused disable must not stop the engine; the audit keeps it.
            self.failures.record("extension failure disable", FailureContext(source=health.extension_id))
            return
        if admission.status not in ACCEPTED:
            self.failures.record(REFUSED_DISABLE, FailureContext(source=health.extension_id))

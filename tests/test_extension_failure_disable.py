# Copyright (c) 2026 Zhambyl Yermagambet
"""Ask again for the automatic disable of a failing extension when a disable is refused."""

from __future__ import annotations

from typing import TYPE_CHECKING, cast

from audit.failures import CoalescingFailureRecorder
from extensions.failure_disable import REFUSED_DISABLE, FailureDisable
from extensions.models.extension_health import HealthPolicy
from extensions.models.lifecycle_state import LifecycleAdmission, LifecycleState
from extensions.pass_health import HealthTracker
from repository.impl.sqlite.extension_health import SqliteExtensionHealth
from tests import foundation_test_events

if TYPE_CHECKING:
    from extensions.lifecycle_control_contract import ExtensionLifecycleControl
    from repository.impl.sqlite.connection import SqliteDatabase

OWNER = "test.failing"
LIMIT = 3
FAILED_AT = 1.0
ENGINE = "engine"


class _RefusingControl:
    """Answer busy, as the manager does while another lifecycle change waits."""

    def __init__(self) -> None:
        self.requests: list[str] = []

    def disable_failed(self, _extension_id: str, request_id: str) -> LifecycleAdmission:
        self.requests.append(request_id)
        return LifecycleAdmission(status="busy", state=LifecycleState())


def test_refused_disable_is_tried_again(main: SqliteDatabase) -> None:
    """A refused automatic disable goes to the audit, and the next failure asks again."""
    audit = foundation_test_events.RecordingAudit()
    control = _RefusingControl()
    disable = FailureDisable(cast("ExtensionLifecycleControl", control), CoalescingFailureRecorder(audit, ENGINE))
    store = SqliteExtensionHealth(main)
    tracker = HealthTracker(store, clock=lambda: FAILED_AT, on_failed=disable, policy=HealthPolicy(LIMIT))

    for _ in range(LIMIT + 1):
        tracker.failed(OWNER, "extension projection")

    assert len(control.requests) == len(("at the limit", "after the limit"))
    assert {error[0] for error in audit.errors} == {f"{ENGINE} ({REFUSED_DISABLE})"}
